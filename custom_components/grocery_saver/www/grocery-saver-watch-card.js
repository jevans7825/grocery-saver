/* Grocery Saver watch list card.
 * One fast card for the whole watch list: search box, sort, tap to add to the shopping list,
 * ⋮ for "pick the product" or "stop watching".
 * type: custom:grocery-saver-watch-card
 */
(() => {
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const money = (n) => (n == null || isNaN(n) ? "" : "$" + Number(n).toFixed(2));
  const SENSOR = "sensor.grocery_saver_watch_list_deals";
  const SORT = "select.grocery_saver_watch_list_sort";
  const COL = { Woolworths: "#178841", Coles: "#e01a22", Aldi: "#1d4fa3", IGA: "#e8590c" };
  const LETTER = { woolworths: ["W", "#178841"], coles: ["C", "#e01a22"], aldi: ["A", "#1d4fa3"], iga: ["I", "#e8590c"] };
  const BROWSE = "https://browse.woolworths.com.au/search?q=";
  const SORTS = [["Deals first", "Deals"], ["A to Z", "A–Z"], ["Cheapest first", "Price"], ["By store", "Store"]];

  // The page opens in its own tab, which we can't read, so the price is typed in here.
  const priceForm = (item, saved) => `<form class="wp" data-item="${esc(item)}">
    <div>Woolworths price for one ${esc(item)}${saved ? " · saved " + money(saved.price) : ""}</div>
    <input name="price" inputmode="decimal" autocomplete="off" enterkeyhint="done" placeholder="$ price you see">
    <button type="submit">Save</button>${saved ? '<button type="button" class="x" data-forget>Forget</button>' : ""}</form>`;
  const readPrice = (text) => { const n = Number(text.replace(/[$\s]/g, "")); return n > 0 ? n : null; };

  const CSS = `
  :host { display:block; }
  .wrap { display:flex; flex-direction:column; gap:10px; }
  .head { border-radius:18px; padding:14px 16px; background: linear-gradient(135deg, rgba(232,89,12,0.18), rgba(232,89,12,0.04)); }
  .head .a { font-size:20px; font-weight:700; }
  .head .b, .head .c { font-size:12.5px; color: var(--secondary-text-color); margin-top:2px; }
  .row2 { display:flex; gap:8px; }
  input { flex:1; min-width:0; font: inherit; font-size:15px; padding:11px 12px; border-radius:12px; border:1px solid var(--divider-color);
    background: var(--secondary-background-color); color: var(--primary-text-color); }
  .btn { border:1px solid var(--divider-color); border-radius:12px; padding:0 12px; background:none; color: var(--primary-text-color);
    font: inherit; font-size:14px; font-weight:600; cursor:pointer; display:inline-flex; align-items:center; gap:6px; white-space:nowrap; min-height:42px; }
  .btn ha-icon { --mdc-icon-size:18px; }
  .btn.pri { background:#e8590c; border-color:#e8590c; color:#fff; }
  .sorts { display:grid; grid-template-columns: repeat(4,1fr); gap:6px; }
  .chip { border:1px solid var(--divider-color); border-radius:999px; padding:8px 4px; background:none; color: var(--primary-text-color);
    font: inherit; font-size:13px; font-weight:600; cursor:pointer; }
  .chip.on { background:#e8590c; border-color:#e8590c; color:#fff; }
  .list { display:flex; flex-direction:column; gap:6px; }
  .it { display:grid; grid-template-columns: 48px 1fr auto 28px; gap:10px; align-items:center; padding:9px 8px 9px 10px; border-radius:14px;
    border:1px solid var(--divider-color); cursor:pointer; -webkit-tap-highlight-color: transparent; }
  .it:active { background: var(--secondary-background-color); }
  .it.deal { border:2px solid #e8590c; background: linear-gradient(90deg, rgba(232,89,12,0.10), transparent 70%); }
  .img { width:48px; height:48px; border-radius:10px; background:#fff; object-fit:contain; display:block; }
  .noimg { width:48px; height:48px; border-radius:10px; background: var(--secondary-background-color); display:flex; align-items:center; justify-content:center; color: var(--secondary-text-color); }
  .t { font-weight:600; font-size:14px; line-height:1.25; }
  .m { font-size:12px; color: var(--secondary-text-color); margin-top:2px; line-height:1.35; }
  .p { text-align:right; }
  .p .v { font-weight:700; font-size:16px; }
  .p .o { font-size:10.5px; white-space:nowrap; margin-top:2px; }
  .more { background:none; border:0; color: var(--secondary-text-color); cursor:pointer; padding:4px; }
  .acts { grid-column: 1 / -1; display:flex; gap:6px; flex-wrap:wrap; padding-top:4px; }
  .acts .btn { min-height:36px; font-size:13px; }
  .warn { color:#e67700; }
  .muted { color: var(--secondary-text-color); font-size:12.5px; }
  .wp { display:flex; flex-wrap:wrap; gap:8px; align-items:center; padding:4px 14px 14px; font-size:14px; }
  .wp input { flex:1; min-width:90px; font: inherit; font-size:16px; padding:10px 12px; border-radius:12px; border:1px solid var(--divider-color);
    background: var(--secondary-background-color); color: var(--primary-text-color); }
  .wp button { border:0; border-radius:12px; padding:11px 16px; font: inherit; font-weight:600; background:#178841; color:#fff; cursor:pointer; }
  .wp .x { background:none; color: var(--secondary-text-color); padding:11px 6px; }
  .wp div { flex:1 0 100%; color: var(--secondary-text-color); }
  .wp { grid-column: 1 / -1; padding:4px 0; }
  a.btn { text-decoration:none; box-sizing:border-box; }
  .toast { position:fixed; left:50%; bottom:24px; transform:translateX(-50%); background:#323232; color:#fff; padding:10px 16px; border-radius:10px; font-size:14px; z-index:10; }
  `;

  class GrocerySaverWatchCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._filter = "";
      this._open = null;
      this._confirm = null;
    }
    setConfig(c) { this._config = c || {}; }
    getCardSize() { return 10; }
    getGridOptions() { return { columns: 12, rows: "auto" }; }

    set hass(hass) {
      const old = this._hass;
      this._hass = hass;
      const st = hass.states[SENSOR], so = hass.states[SORT];
      if (!old || !this._built || old.states[SENSOR] !== st || old.states[SORT] !== so) this._render();
    }

    _call(domain, service, data) { return this._hass.callService(domain, service, data); }
    _toast(t) {
      const d = document.createElement("div"); d.className = "toast"; d.textContent = t;
      this.shadowRoot.appendChild(d); setTimeout(() => d.remove(), 2200);
    }
    _navigate(path) {
      history.pushState(null, "", path);
      window.dispatchEvent(new CustomEvent("location-changed", { detail: { replace: false } }));
    }

    _ensureShell() {
      if (this._built) return;
      this.shadowRoot.innerHTML = `<style>${CSS}</style><div class="wrap">
        <div class="head"><div class="a"></div><div class="b"></div><div class="c">Tap: add to list · ⋮: price history, pick product or stop watching</div></div>
        <form class="row2 add"><input placeholder="Watch: milk 2L, eggs…" enterkeyhint="done" autocomplete="off"><button class="btn pri" type="submit"><ha-icon icon="mdi:eye-plus-outline"></ha-icon>Watch</button></form>
        <div class="row2"><input class="filter" placeholder="Find in your watch list" autocomplete="off" type="search">
          <button class="btn" data-act="mylist"><ha-icon icon="mdi:playlist-plus"></ha-icon>My list</button>
          <button class="btn" data-act="check"><ha-icon icon="mdi:refresh"></ha-icon>Check</button></div>
        <div class="sorts"></div>
        <div class="list"></div></div>`;
      const r = this.shadowRoot;
      r.querySelector("form.add").addEventListener("submit", (e) => {
        e.preventDefault();
        const i = r.querySelector("form.add input");
        const v = i.value.trim(); i.value = "";
        if (v) this._call("grocery_saver", "watch_add", { items: v }).then(() => this._toast("Watching " + v), (er) => this._toast(er.message));
      });
      const f = r.querySelector("input.filter");
      f.addEventListener("input", () => { this._filter = f.value.trim().toLowerCase(); this._renderList(); });
      r.querySelector('[data-act="mylist"]').addEventListener("click", () =>
        this._call("grocery_saver", "watch_from_list", {}).then(() => this._toast("Added your shopping list"), (er) => this._toast(er.message)));
      r.querySelector('[data-act="check"]').addEventListener("click", () =>
        this._call("grocery_saver", "refresh_watch", {}).then(() => {}, (er) => this._toast(er.message)) && this._toast("Checking prices…"));
      r.querySelector(".list").addEventListener("click", (e) => this._click(e));
      r.querySelector(".list").addEventListener("submit", (e) => {
        e.preventDefault();
        const price = readPrice(e.target.querySelector("input").value);
        if (price == null) { this._toast("Type a price, like 3.40"); return; }
        this._savePrice(e.target.dataset.item, price);
      });
      this._built = true;
    }

    _render() {
      if (!this._hass) return;
      this._ensureShell();
      const st = this._hass.states[SENSOR];
      const a = (st && st.attributes) || {};
      const n = Number(st ? st.state : 0) || 0;
      const r = this.shadowRoot;
      r.querySelector(".head .a").textContent = n ? n + (n === 1 ? " genuine deal" : " genuine deals") : "No deals right now";
      let b = a.running ? "Checking " + (a.watching || 0) + " items…" : "Watching " + (a.watching || 0) + " items";
      if (!a.running && a.last_run) {
        const mins = Math.round((Date.now() - new Date(a.last_run)) / 60000);
        b += " · checked " + (mins < 60 ? mins + " min" : Math.round(mins / 60) + " h") + " ago";
      }
      r.querySelector(".head .b").textContent = b + " · nightly at 3:17 am";
      const cur = (this._hass.states[SORT] || {}).state || "Deals first";
      r.querySelector(".sorts").innerHTML = SORTS.map(([o, l]) => `<button class="chip ${o === cur ? "on" : ""}" data-sort="${o}">${l}</button>`).join("");
      r.querySelectorAll("[data-sort]").forEach((el) => el.addEventListener("click", () =>
        this._call("select", "select_option", { entity_id: SORT, option: el.dataset.sort })));
      this._rows = a.rows || [];
      this._renderList();
    }

    _renderList() {
      const list = this.shadowRoot.querySelector(".list");
      if (!list) return;
      const q = this._filter;
      const rows = this._rows.filter((x) => !q || (x.item || "").toLowerCase().includes(q) || (x.name || "").toLowerCase().includes(q));
      if (!rows.length) {
        list.innerHTML = `<div class="muted">${this._rows.length ? "Nothing matches “" + esc(q) + "”." : "Nothing on your watch list yet. Add things you buy often above."}</div>`;
        return;
      }
      // Don't lose a half-typed price when the list refreshes.
      const old = list.querySelector(".wp input");
      const keep = old && old.closest(".it").dataset.uid === this._open ? old.value : "";
      const focused = old && this.shadowRoot.activeElement === old;
      list.innerHTML = rows.map((x) => this._row(x)).join("");
      const box = list.querySelector(".wp input");
      if (box) { box.value = keep; if (focused) box.focus(); }
    }

    _row(x) {
      const img = x.image ? `<img class="img" src="${esc(x.image)}" loading="lazy" alt="">`
        : `<div class="noimg"><ha-icon icon="${x.status === "not_found" ? "mdi:help-circle-outline" : "mdi:timer-sand"}"></ha-icon></div>`;
      let m;
      if (x.status === "checking") m = "Checking prices…";
      else if (x.status === "not_found") m = `<span class="warn">Not found. Tap ⋮ to pick the product</span>`;
      else {
        m = `<span style="color:${COL[x.store] || "inherit"};font-weight:600">${esc(x.store)}</span>${x.unit ? " · " + esc(x.unit) : ""}`;
        if (x.similar) m += ` · <span class="warn">${esc(x.size_note || "similar")}</span>`;
        if (x.paid) {
          const d = new Date(x.paid.date + "T12:00:00");
          m += `<br>You paid ${money(x.paid.price)} at ${esc(x.paid.store)} on ${d.toLocaleDateString(undefined, { day: "numeric", month: "short" })}`;
        }
        if (x.saving) m += `<br><span style="color:#e8590c;font-weight:600">${x.verdict === "great" ? "🔥 " : "✓ "}${esc(x.reason || "usually " + money(x.usual))}</span>`;
      }
      const p = x.prices || {};
      const others = Object.keys(LETTER).filter((k) => p[k] != null)
        .map((k) => `<span style="color:${LETTER[k][1]};font-weight:700">${LETTER[k][0]}</span> ${Number(p[k]).toFixed(2)}`).join("&nbsp; ");
      const open = this._open === x.uid;
      const confirm = this._confirm === x.uid;
      const acts = open ? `<div class="acts">
          <button class="btn" data-a="add2" data-uid="${esc(x.uid)}"><ha-icon icon="mdi:numeric-2-box-outline"></ha-icon>Add 2</button>
          <button class="btn" data-a="pick" data-uid="${esc(x.uid)}"><ha-icon icon="mdi:swap-horizontal"></ha-icon>Pick product</button>
          <button class="btn" data-a="hist" data-uid="${esc(x.uid)}"><ha-icon icon="mdi:chart-line"></ha-icon>Price history</button>
          ${this._woolies() ? `<a class="btn" href="${BROWSE}${encodeURIComponent(x.item)}" target="_blank" rel="noopener noreferrer"><ha-icon icon="mdi:open-in-new"></ha-icon>Woolworths</a>` : ""}
          <button class="btn" data-a="stop" data-uid="${esc(x.uid)}" style="${confirm ? "background:#c92a2a;border-color:#c92a2a;color:#fff" : ""}"><ha-icon icon="mdi:eye-off-outline"></ha-icon>${confirm ? "Tap again to stop" : "Stop watching"}</button>
        </div>${this._woolies() ? priceForm(x.item, x.saved) : ""}` : "";
      return `<div class="it ${x.saving ? "deal" : ""}" data-uid="${esc(x.uid)}">${img}
        <div><div class="t">${esc(x.item)}</div><div class="m">${m}</div></div>
        <div class="p"><div class="v">${money(x.price)}</div><div class="o">${others}</div></div>
        <button class="more" data-a="more" data-uid="${esc(x.uid)}" aria-label="More"><ha-icon icon="mdi:dots-vertical"></ha-icon></button>${acts}</div>`;
    }

    _woolies() { return !!this._hass.states["sensor.grocery_saver_woolworths_total"]; }

    async _savePrice(item, price) {
      try {
        await this._hass.connection.sendMessagePromise({ type: "grocery_saver/price/save", item, price });
        this._toast(price == null ? "Forgot that price" : "Saved " + money(price) + " for " + item);
        this._open = null; this._renderList();
      } catch (e) { this._toast(e.message || "Couldn't save that price"); }
    }

    _find(uid) { return this._rows.find((x) => x.uid === uid); }

    async _add(x, qty) {
      const data = { item: x.item, qty };
      if (x.store_key) data.store = x.store_key;
      if (x.product_id) data.product_id = String(x.product_id);
      try { await this._call("grocery_saver", "add_item", data); this._toast("Added " + (qty > 1 ? qty + " × " : "") + x.item); }
      catch (e) { this._toast(e.message || "Couldn't add that"); }
    }

    async _click(e) {
      if (e.target.closest("a")) return; // let the link open
      const form = e.target.closest(".wp");
      if (form) {
        if (e.target.closest("[data-forget]")) this._savePrice(form.dataset.item, null);
        return;
      }
      const btn = e.target.closest("[data-a]");
      const rowEl = e.target.closest(".it");
      if (!rowEl) return;
      const x = this._find((btn || rowEl).dataset.uid);
      if (!x) return;
      if (!btn) { this._add(x, 1); return; }
      e.stopPropagation();
      const a = btn.dataset.a;
      if (a === "more") { this._open = this._open === x.uid ? null : x.uid; this._confirm = null; this._renderList(); }
      else if (a === "add2") { this._open = null; this._renderList(); this._add(x, 2); }
      else if (a === "hist") { this._open = null; this._navigate("/dashboard-groceries/compare#item=" + encodeURIComponent(x.item)); }
      else if (a === "pick") {
        try { await this._call("select", "select_option", { entity_id: "select.grocery_saver_fix_a_match", option: x.item }); } catch (er) { this._toast(er.message); return; }
        this._navigate("/dashboard-groceries/fix");
      } else if (a === "stop") {
        if (this._confirm !== x.uid) { this._confirm = x.uid; this._renderList(); return; }
        this._open = this._confirm = null;
        try { await this._call("grocery_saver", "watch_remove", { item: x.uid }); this._toast("Stopped watching " + x.item); }
        catch (er) { this._toast(er.message); }
      }
    }
  }

  if (!customElements.get("grocery-saver-watch-card")) {
    customElements.define("grocery-saver-watch-card", GrocerySaverWatchCard);
    window.customCards = window.customCards || [];
    window.customCards.push({ type: "grocery-saver-watch-card", name: "Grocery Saver watch list",
      description: "Your whole watch list in one fast card: sort, search, tap to add." });
  }
})();
