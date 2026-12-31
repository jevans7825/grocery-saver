/* Grocery Saver shop card.
 * Big tap-to-tick shopping list for use in the shop. Each phone remembers its own
 * list and store, so two people can shop from different lists at the same time.
 * type: custom:grocery-saver-shop-card
 */
(() => {
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const money = (n) => (n == null || isNaN(n) ? "" : "$" + Number(n).toFixed(2));
  const STORE_COLOURS = { Aldi: "#1d4fa3", Woolworths: "#178841", Coles: "#e01a22", IGA: "#e8590c" };
  const STORES = [["", "Any"], ["aldi", "Aldi"], ["woolworths", "Woolies"], ["coles", "Coles"], ["iga", "IGA"]];
  const BROWSE = "https://browse.woolworths.com.au/search?q=";
  const KEY_LIST = "grocery_saver_shop_list";
  const KEY_STORE = "grocery_saver_shop_at";

  // The page opens in its own tab, which we can't read, so the price is typed in here.
  const priceForm = (item, saved) => `<form class="wp" data-item="${esc(item)}">
    <div>Woolworths price for one ${esc(item)}${saved ? " · saved " + money(saved.price) : ""}</div>
    <input name="price" inputmode="decimal" autocomplete="off" enterkeyhint="done" placeholder="$ price you see">
    <button type="submit">Save</button>${saved ? '<button type="button" class="x" data-forget>Forget</button>' : ""}</form>`;
  const readPrice = (text) => { const n = Number(text.replace(/[$\s]/g, "")); return n > 0 ? n : null; };

  const CSS = `
  :host { display:block; max-width: 640px; margin: 0 auto; }
  .wrap { display:flex; flex-direction:column; gap:10px; }
  .chips { display:flex; gap:8px; overflow-x:auto; padding:2px 0 4px; scrollbar-width:none; }
  .chips::-webkit-scrollbar { display:none; }
  .chip { flex:0 0 auto; border:1px solid var(--divider-color); background:none; color: var(--primary-text-color);
    border-radius:999px; padding:10px 16px; font: inherit; font-size:15px; font-weight:600; cursor:pointer; white-space:nowrap; }
  .chip.on { background: var(--chip-on, #7048e8); border-color: var(--chip-on, #7048e8); color:#fff; }
  .chip .n { opacity:.75; font-weight:500; margin-left:4px; }
  .stores { display:grid; grid-template-columns: repeat(5, 1fr); gap:8px; }
  .stores .chip { text-align:center; padding:12px 4px; }
  .hero { border-radius:20px; padding:16px 18px; color:#fff; background: linear-gradient(135deg, #0f5132 0%, #198754 100%); }
  .hero .l { font-size:13px; font-weight:700; letter-spacing:.06em; text-transform:uppercase; opacity:.85; }
  .hero .row { display:flex; align-items:baseline; gap:10px; }
  .hero .a { font-size:30px; font-weight:800; flex:1; }
  .hero .b { font-size:18px; font-weight:600; }
  .hero .c { font-size:13px; opacity:.9; margin-top:2px; }
  .group { border:1px solid var(--divider-color); border-radius:16px; overflow:hidden; background: var(--ha-card-background, var(--card-background-color)); }
  .gh { display:flex; align-items:center; gap:6px; padding:10px 14px 4px; font-size:13px; font-weight:700; letter-spacing:.05em;
    text-transform:uppercase; color: var(--primary-color); }
  .gh ha-icon { --mdc-icon-size:18px; }
  .item { display:flex; align-items:center; gap:14px; padding:14px; cursor:pointer; user-select:none; -webkit-tap-highlight-color: transparent;
    border-top:1px solid var(--divider-color); transition: opacity .25s; }
  .gh + .item { border-top:0; }
  .item:active { background: var(--secondary-background-color); }
  .circle { width:34px; height:34px; border-radius:50%; border:3px solid var(--secondary-text-color); flex:0 0 34px;
    display:flex; align-items:center; justify-content:center; color:#fff; }
  .item.ticking { opacity:.45; }
  .item.ticking .circle { background: var(--success-color, #2f9e44); border-color: var(--success-color, #2f9e44); }
  .item.ticking .name { text-decoration: line-through; }
  .body { flex:1; min-width:0; }
  .name { font-size:20px; font-weight:700; line-height:1.25; }
  .sub { font-size:14px; color: var(--secondary-text-color); margin-top:2px; }
  .qty { font-size:20px; font-weight:800; color: var(--primary-color); }
  .else { border:1px solid var(--divider-color); border-radius:16px; padding:12px 16px; font-size:15px; }
  .else ul { margin:6px 0 4px; padding-left:20px; }
  .else li { margin:4px 0; }
  .muted { color: var(--secondary-text-color); font-size:13px; }
  .tools { display:grid; grid-template-columns: 1fr 1fr; gap:8px; }
  .btn { border:1px solid var(--divider-color); border-radius:16px; padding:15px 10px; background:none; color: var(--primary-text-color);
    font: inherit; font-size:16px; font-weight:600; cursor:pointer; display:flex; align-items:center; justify-content:center; gap:8px; }
  .btn:disabled { opacity:.4; cursor:default; }
  .btn ha-icon { --mdc-icon-size:22px; }
  .add { display:flex; gap:8px; }
  .add input { flex:1; min-width:0; font: inherit; font-size:16px; padding:14px; border-radius:14px; border:1px solid var(--divider-color);
    background: var(--secondary-background-color); color: var(--primary-text-color); }
  .add .btn { padding:0 18px; background: var(--primary-color); color:#fff; border:0; }
  .again { display:grid; grid-template-columns: 1fr 1fr; gap:8px; }
  .ag { border:1px dashed var(--divider-color); border-radius:12px; padding:10px 12px; background:none; color: var(--primary-text-color);
    font: inherit; font-size:14px; text-align:left; cursor:pointer; display:flex; gap:8px; align-items:center; }
  .ag ha-icon { --mdc-icon-size:18px; color: var(--primary-color); flex:0 0 18px; }
  .h { font-size:14px; font-weight:600; color: var(--secondary-text-color); display:flex; align-items:center; gap:6px; margin-top:6px; }
  .h ha-icon { --mdc-icon-size:18px; }
  .done { text-align:center; padding:26px 10px; font-size:18px; border:1px dashed var(--divider-color); border-radius:16px; }
  .err { color: var(--error-color, #db4437); font-size:14px; }
  .wp { display:flex; flex-wrap:wrap; gap:8px; align-items:center; padding:4px 14px 14px; font-size:14px; }
  .wp input { flex:1; min-width:90px; font: inherit; font-size:16px; padding:10px 12px; border-radius:12px; border:1px solid var(--divider-color);
    background: var(--secondary-background-color); color: var(--primary-text-color); }
  .wp button { border:0; border-radius:12px; padding:11px 16px; font: inherit; font-weight:600; background:#178841; color:#fff; cursor:pointer; }
  .wp .x { background:none; color: var(--secondary-text-color); padding:11px 6px; }
  .wp div { flex:1 0 100%; color: var(--secondary-text-color); }
  .wl { flex:0 0 auto; color:#178841; border:1px solid #178841; border-radius:10px; padding:8px 10px; font-size:13px; font-weight:700; text-decoration:none; }
  .toast { position:fixed; left:50%; bottom:24px; transform:translateX(-50%); background:#323232; color:#fff; padding:10px 16px;
    border-radius:10px; font-size:14px; z-index:10; }
  `;

  class GrocerySaverShopCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this._view = null;
      this._ticking = new Set();
      this._undo = [];
      this._busyUntil = 0;
      this._err = "";
      this._priceFor = null;
    }

    setConfig(config) { this._config = config || {}; }
    getCardSize() { return 12; }
    getGridOptions() { return { columns: 12, rows: "auto" }; }

    set hass(hass) {
      const first = !this._hass;
      this._hass = hass;
      if (first) { this._load(); this._subscribe(); }
    }

    connectedCallback() { if (this._hass && !this._unsub) { this._subscribe(); this._load(); } }
    disconnectedCallback() {
      if (this._unsub) { this._unsub.then((u) => u && u()).catch(() => {}); this._unsub = null; }
    }

    get _list() { try { return localStorage.getItem(KEY_LIST) || "main"; } catch (e) { return "main"; } }
    set _list(v) { try { localStorage.setItem(KEY_LIST, v); } catch (e) {} }
    get _store() { try { return localStorage.getItem(KEY_STORE) || ""; } catch (e) { return ""; } }
    set _store(v) { try { localStorage.setItem(KEY_STORE, v); } catch (e) {} }

    _ws(msg) { return this._hass.connection.sendMessagePromise(msg); }

    _subscribe() {
      if (!this._hass || this._unsub) return;
      this._unsub = this._hass.connection
        .subscribeMessage(() => {
          clearTimeout(this._t);
          this._t = setTimeout(() => this._load(), 400);
        }, { type: "grocery_saver/shop/subscribe" })
        .catch(() => null);
    }

    async _load() {
      if (!this._hass) return;
      try {
        const v = await this._ws({ type: "grocery_saver/shop/view", list: this._list, shop_at: this._store });
        this._view = v;
        this._err = "";
        // Keep "mine" as the saved choice so it follows whoever is logged in on this phone.
        if (this._list !== "mine" && v.list.key !== this._list) this._list = v.list.key;
        const uids = new Set(v.rows.map((r) => r.uid));
        for (const u of [...this._ticking]) if (!uids.has(u)) this._ticking.delete(u);
      } catch (e) {
        this._err = e.message || String(e);
      }
      this._render();
    }

    _toast(text) {
      const t = document.createElement("div");
      t.className = "toast";
      t.textContent = text;
      this.shadowRoot.appendChild(t);
      setTimeout(() => t.remove(), 2200);
    }

    async _tick(uid, name) {
      const now = Date.now();
      // The next item slides up under your finger, so ignore quick repeat taps.
      if (now < this._busyUntil || this._ticking.has(uid)) return;
      this._busyUntil = now + 700;
      this._ticking.add(uid);
      this._render();
      const list = this._view.list.key;
      try {
        await this._ws({ type: "grocery_saver/shop/tick", list, uid });
        this._undo.push({ list, uid, name });
        this._undo = this._undo.slice(-20);
      } catch (e) {
        this._ticking.delete(uid);
        this._toast(e.message || "Couldn't tick that");
      }
      setTimeout(() => this._load(), 450);
    }

    async _undoTick() {
      const last = this._undo.pop();
      if (!last) return;
      try {
        await this._ws({ type: "grocery_saver/shop/tick", list: last.list, uid: last.uid, done: false });
        this._toast("Put back: " + last.name);
      } catch (e) {
        this._toast(e.message || "Couldn't undo");
      }
      this._load();
    }

    async _clear() {
      try { await this._ws({ type: "grocery_saver/shop/clear", list: this._view.list.key }); } catch (e) { this._toast(e.message); }
      this._undo = this._undo.filter((u) => u.list !== this._view.list.key);
      this._load();
    }

    async _add(text) {
      if (!text.trim()) return;
      try {
        const r = await this._ws({ type: "grocery_saver/shop/add", list: this._view.list.key, text });
        const n = [...(r.added || []), ...(r.merged || [])];
        if (n.length) this._toast("Added " + n.join(", "));
      } catch (e) { this._toast(e.message || "Couldn't add that"); }
      this._load();
    }

    async _savePrice(item, price) {
      try {
        await this._ws({ type: "grocery_saver/price/save", item, price });
        this._toast(price == null ? "Forgot that price" : "Saved " + money(price) + " for " + item);
        const box = this.shadowRoot.querySelector(".wp input");
        if (box) box.value = "";
        this._priceFor = null;
      } catch (e) { this._toast(e.message || "Couldn't save that price"); return; }
      this._load();
    }

    _pickList(key) { this._list = key; this._undo = []; this._ticking.clear(); this._load(); }
    _pickStore(key) { this._store = key; this._load(); }

    _render() {
      const v = this._view;
      const uid = this._hass && this._hass.user ? this._hass.user.id : "";
      if (!v) {
        this.shadowRoot.innerHTML = `<style>${CSS}</style><div class="wrap">${this._err ? `<div class="err">${esc(this._err)}</div>` : '<div class="muted">Loading…</div>'}</div>`;
        return;
      }
      const mineSaved = this._list === "mine";
      const lists = v.lists || [];
      const mine = lists.find((x) => x.owner && x.owner === uid);
      const chips = [];
      for (const x of lists) {
        if (x.owner && x.owner === uid) continue;
        chips.push({ key: x.key, name: x.name, count: x.count });
        if (x.key === "main") chips.push({ key: "mine", name: "My list", count: mine ? mine.count : 0, mine: true });
      }
      const isOn = (c) => (c.mine ? mineSaved || (mine && v.list.key === mine.key) : !mineSaved && v.list.key === c.key);
      const listName = mine && v.list.key === mine.key ? "My list" : v.list.name;

      let groups = "";
      let open = false;
      for (const r of v.rows) {
        if (r.header) {
          if (open) groups += "</div>";
          groups += `<div class="group"><div class="gh"><ha-icon icon="${esc(r.icon)}"></ha-icon>${esc(r.group)}</div>`;
          open = true;
        }
        const t = this._ticking.has(r.uid);
        const sub = [r.store && r.price != null ? `<span style="color:${STORE_COLOURS[r.store] || "inherit"};font-weight:600">${esc(r.store)}</span> ${money(r.price)}` : "",
          r.special ? "🏷️ special" : "", r.note ? esc(r.note) : ""].filter(Boolean).join(" · ");
        groups += `<div class="item ${t ? "ticking" : ""}" data-uid="${esc(r.uid)}" data-name="${esc(r.name)}">
          <div class="circle">${t ? '<ha-icon icon="mdi:check" style="--mdc-icon-size:22px"></ha-icon>' : ""}</div>
          <div class="body"><div class="name">${esc(r.name)}</div>${sub ? `<div class="sub">${sub}</div>` : ""}</div>
          ${r.qty > 1 ? `<div class="qty">×${r.qty}</div>` : ""}
          ${r.query ? `<a class="wl" href="${BROWSE}${encodeURIComponent(r.query)}" target="_blank" rel="noopener noreferrer" data-price="${esc(r.uid)}">Woolies</a>` : ""}</div>`;
        if (r.query && this._priceFor === r.uid) groups += priceForm(r.query, r.saved);
      }
      if (open) groups += "</div>";
      if (!v.rows.length) {
        groups = `<div class="done">${v.elsewhere.length ? "Nothing else to get here 👍" : "All done! 🎉"}</div>`;
      }

      const sub = (v.shop_at ? `Cheapest at ${esc(v.shop_at)} · ` : "") + "tap an item when it's in the trolley";
      const elsewhere = v.elsewhere.length
        ? `<div class="else"><b>Cheaper at other stores (${v.elsewhere.length})</b><ul>${v.elsewhere
            .map((e) => `<li>${e.qty > 1 ? e.qty + " × " : ""}${esc(e.name)} · ${esc(e.store)} ${money(e.price)}</li>`)
            .join("")}</ul><div class="muted">Tap "Any" to show these in the list.</div></div>`
        : "";
      const again = (v.suggestions || []).length
        ? `<div class="h"><ha-icon icon="mdi:history"></ha-icon>Buy again</div><div class="again">${v.suggestions
            .map((s) => `<button class="ag" data-again="${esc(s.name)}"><ha-icon icon="mdi:plus-circle-outline"></ha-icon><span>${esc(s.name)}</span></button>`)
            .join("")}</div>`
        : "";
      const lastUndo = this._undo[this._undo.length - 1];
      // Don't lose what someone is typing when the list refreshes.
      const oldInput = this.shadowRoot.querySelector("form.add input");
      const typed = oldInput ? oldInput.value : "";
      const focused = oldInput && this.shadowRoot.activeElement === oldInput;

      const oldPrice = this.shadowRoot.querySelector(".wp input");
      const typedPrice = oldPrice ? oldPrice.value : "";
      const priceFocused = oldPrice && this.shadowRoot.activeElement === oldPrice;

      this.shadowRoot.innerHTML = `<style>${CSS}</style><div class="wrap">
        <div class="chips">${chips
          .map((c) => `<button class="chip ${isOn(c) ? "on" : ""}" data-list="${esc(c.key)}">${esc(c.name)}${c.count ? `<span class="n">${c.count}</span>` : ""}</button>`)
          .join("")}</div>
        <div class="hero"><div class="l">${esc(listName)}</div>
          <div class="row"><div class="a">${v.count ? v.count + " to get" : "All done! 🎉"}</div><div class="b">${v.estimate ? "about " + money(v.estimate) : ""}</div></div>
          <div class="c">${sub}${v.pricing ? " · checking prices…" : ""}</div></div>
        <div class="stores">${STORES.map(([k, n]) => {
          const on = (this._store || "") === k;
          const col = { aldi: "#1d4fa3", woolworths: "#178841", coles: "#e01a22", iga: "#e8590c", "": "#495057" }[k];
          return `<button class="chip ${on ? "on" : ""}" style="--chip-on:${col}" data-store="${k}">${n}</button>`;
        }).join("")}</div>
        ${groups}
        ${elsewhere}
        <div class="tools">
          <button class="btn" data-act="undo" ${lastUndo ? "" : "disabled"}><ha-icon icon="mdi:undo"></ha-icon>${lastUndo ? "Undo" : "Undo tick"}</button>
          <button class="btn" data-act="clear" ${v.ticked ? "" : "disabled"}><ha-icon icon="mdi:broom"></ha-icon>Clear ticked${v.ticked ? " (" + v.ticked + ")" : ""}</button>
        </div>
        <form class="add"><input placeholder="Forgot something? Add it here" enterkeyhint="done" autocomplete="off"><button class="btn" type="submit"><ha-icon icon="mdi:plus"></ha-icon></button></form>
        ${again}
        ${this._err ? `<div class="err">${esc(this._err)}</div>` : ""}
      </div>`;

      const root = this.shadowRoot;
      root.querySelectorAll("[data-list]").forEach((b) => b.addEventListener("click", () => this._pickList(b.dataset.list)));
      root.querySelectorAll("[data-store]").forEach((b) => b.addEventListener("click", () => this._pickStore(b.dataset.store)));
      root.querySelectorAll(".item").forEach((el) => el.addEventListener("click", () => this._tick(el.dataset.uid, el.dataset.name)));
      root.querySelectorAll("[data-price]").forEach((a) => a.addEventListener("click", (e) => {
        e.stopPropagation(); // opening the page isn't ticking the item
        const uid = a.dataset.price;
        // Let the link open first, then show the price box ready for when they come back.
        setTimeout(() => {
          const box = this.shadowRoot.querySelector(".wp input");
          if (box && this._priceFor !== uid) box.value = "";
          this._priceFor = uid; this._render();
        }, 0);
      }));
      const wp = root.querySelector(".wp");
      if (wp) {
        const box = wp.querySelector("input");
        box.value = typedPrice;
        if (priceFocused) box.focus();
        wp.addEventListener("submit", (e) => {
          e.preventDefault();
          const price = readPrice(box.value);
          if (price == null) { this._toast("Type a price, like 3.40"); return; }
          this._savePrice(wp.dataset.item, price);
        });
        const forget = wp.querySelector("[data-forget]");
        if (forget) forget.addEventListener("click", () => this._savePrice(wp.dataset.item, null));
      }
      root.querySelectorAll("[data-again]").forEach((b) => b.addEventListener("click", () => this._add(b.dataset.again)));
      const u = root.querySelector('[data-act="undo"]');
      if (u) u.addEventListener("click", () => this._undoTick());
      const c = root.querySelector('[data-act="clear"]');
      if (c) c.addEventListener("click", () => this._clear());
      const f = root.querySelector("form.add");
      const inp = f.querySelector("input");
      inp.value = typed;
      if (focused) inp.focus();
      f.addEventListener("submit", (e) => {
        e.preventDefault();
        const i = f.querySelector("input");
        const text = i.value;
        i.value = "";
        this._add(text);
      });
    }
  }

  if (!customElements.get("grocery-saver-shop-card")) {
    customElements.define("grocery-saver-shop-card", GrocerySaverShopCard);
    window.customCards = window.customCards || [];
    window.customCards.push({
      type: "grocery-saver-shop-card",
      name: "Grocery Saver shop list",
      description: "Big tap-to-tick shopping list. Each phone picks its own list and store.",
    });
  }
})();
