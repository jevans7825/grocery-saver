/* Grocery Saver receipts card.
 * Snap a grocery receipt; AI reads it, it's saved, and every item is priced at
 * the other supermarkets so you can see where you'd have paid less.
 * type: custom:grocery-saver-receipts-card
 */
(() => {
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const money = (n) => (n == null || isNaN(n) ? "" : "$" + Number(n).toFixed(2));
  const COLOURS = { woolworths: "#178841", coles: "#e01a22", aldi: "#1d4fa3", iga: "#e8590c" };
  const NAMES = { woolworths: "Woolies", coles: "Coles", aldi: "Aldi", iga: "IGA" };
  const niceDate = (d) => {
    if (!d) return "";
    const dt = new Date(d + "T12:00:00");
    return isNaN(dt) ? d : dt.toLocaleDateString(undefined, { weekday: "short", day: "numeric", month: "short", year: "numeric" });
  };

  const CSS = `
  :host { display:block; --gs-accent: #146c43; max-width: 980px; margin: 0 auto; }
  ha-card { overflow:hidden; }
  .wrap { padding:16px; }
  .top { display:flex; align-items:center; gap:10px; margin-bottom:12px; }
  .title { font-size:22px; font-weight:600; flex:1; display:flex; align-items:center; gap:8px; }
  .title ha-icon { color: var(--gs-accent); }
  .month { background: linear-gradient(135deg, #0f5132, #198754); color:#fff; border-radius:16px; padding:14px 16px; margin-bottom:12px; }
  .month .l { font-size:12px; letter-spacing:.1em; opacity:.85; }
  .month .v { font-size:30px; font-weight:700; }
  .month .s { font-size:13px; opacity:.9; }
  .btn { border:0; border-radius:12px; padding:12px 16px; cursor:pointer; font: inherit; font-weight:600;
    background: var(--gs-accent); color:#fff; display:inline-flex; align-items:center; gap:8px; justify-content:center; }
  .btn.big { width:100%; padding:16px; font-size:16px; }
  .btn.ghost { background: var(--secondary-background-color); color: var(--primary-text-color); }
  .btn.danger { background: var(--error-color, #db4437); }
  .btn.small { padding:7px 12px; font-size:13px; border-radius:999px; }
  .btn:disabled { opacity:.5; cursor:default; }
  .btn ha-icon { --mdc-icon-size:20px; }
  .list { display:flex; flex-direction:column; gap:8px; margin-top:14px; }
  .rc { display:flex; gap:12px; align-items:center; padding:12px; border:1px solid var(--divider-color); border-radius:14px; cursor:pointer; }
  .rc:hover { background: var(--secondary-background-color); }
  .rc .ic { width:40px; height:40px; border-radius:10px; display:flex; align-items:center; justify-content:center; color:#fff; font-weight:700; flex:0 0 40px; }
  .rc .b { flex:1; min-width:0; }
  .rc .n { font-weight:600; }
  .rc .m { font-size:12px; color: var(--secondary-text-color); }
  .rc .t { font-weight:700; font-size:17px; }
  .good { color: var(--success-color, #2f9e44); }
  .bad { color: #e8590c; }
  .muted { color: var(--secondary-text-color); font-size:12px; }
  .status { display:flex; align-items:center; gap:10px; padding:12px; border-radius:12px; background: var(--secondary-background-color); margin:10px 0; font-size:14px; }
  .status ha-icon { --mdc-icon-size:22px; }
  .spin { animation: spin 1.2s linear infinite; }
  @keyframes spin { to { transform: rotate(360deg); } }
  .err { color: var(--error-color, #db4437); padding:10px 0; }
  .head { display:flex; align-items:flex-start; gap:10px; margin-bottom:6px; }
  .head .b { flex:1; }
  .head h2 { margin:0; font-size:22px; }
  .verdicts { display:flex; flex-direction:column; gap:8px; margin:12px 0; }
  .vd { border-radius:12px; padding:10px 12px; border-left:5px solid; background: var(--secondary-background-color); font-size:14px; }
  .vd b { font-size:16px; }
  table { width:100%; border-collapse:collapse; font-size:14px; margin-top:6px; }
  th { text-align:right; font-size:12px; color: var(--secondary-text-color); font-weight:600; padding:6px 4px; border-bottom:1px solid var(--divider-color); }
  th:first-child, td:first-child { text-align:left; }
  td { padding:8px 4px; border-bottom:1px solid var(--divider-color); text-align:right; vertical-align:top; white-space:nowrap; }
  td:first-child { white-space:normal; }
  td .sm { font-size:11px; color: var(--secondary-text-color); white-space:normal; }
  td.win { color: var(--success-color, #2f9e44); font-weight:700; }
  td[data-toggle] { cursor:pointer; }
  td.maybe { color: var(--secondary-text-color); font-style: italic; }
  td .sm { max-width: 120px; margin-left:auto; }
  td:first-child .sm { max-width:none; margin-left:0; }
  .pick { width:18px; height:18px; accent-color: var(--gs-accent); vertical-align:-3px; margin-right:6px; }
  .bar { display:flex; gap:8px; flex-wrap:wrap; margin-top:12px; }
  .photo { width:100%; border-radius:12px; margin-top:10px; }
  .edit input { font: inherit; color: var(--primary-text-color); background: var(--secondary-background-color);
    border:1px solid var(--divider-color); border-radius:8px; padding:6px 8px; box-sizing:border-box; width:100%; }
  .edit td input.n { min-width:140px; }
  .edit td input.q { width:46px; }
  .edit td input.p { width:70px; }
  .toast { position:sticky; bottom:8px; margin-top:10px; background: var(--primary-text-color); color: var(--card-background-color); padding:10px 14px; border-radius:10px; font-size:14px; }
  .ins { display:grid; grid-template-columns: repeat(auto-fit, minmax(260px, 1fr)); gap:10px; margin-top:14px; }
  .box { border:1px solid var(--divider-color); border-radius:14px; padding:12px; }
  .h { font-weight:600; font-size:14px; margin-bottom:8px; }
  .kv { display:flex; justify-content:space-between; gap:8px; font-size:14px; margin:6px 0 3px; }
  .bar2 { height:8px; border-radius:4px; background: var(--divider-color); overflow:hidden; }
  .bar2 > div { height:100%; border-radius:4px; }
  .cols { display:flex; gap:8px; align-items:flex-end; }
  .col { flex:1; text-align:center; }
  .colbar { height:80px; display:flex; align-items:flex-end; }
  .colbar > div { width:100%; background: var(--gs-accent); border-radius:6px 6px 0 0; min-height:2px; }
  .col .sm { font-size:11px; }
  a[data-editbudget] { color: var(--primary-color); cursor:pointer; text-decoration:underline; }
  .row2 { display:flex; gap:8px; align-items:center; }
  .row2 input { font: inherit; color: var(--primary-text-color); background: var(--secondary-background-color);
    border:1px solid var(--divider-color); border-radius:8px; padding:7px 10px; width:110px; }
  .empty { text-align:center; color: var(--secondary-text-color); padding:20px 0 6px; font-size:14px; }
  `;

  class GrocerySaverReceiptsCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this.s = { view: "list", receipts: [], month: null, receipt: null, photo: null, showPhoto: false,
                 busy: false, error: "", toast: "", editing: false, picked: {}, confirmDelete: false };
    }
    setConfig(config) { this.config = { title: "Receipts", ...config }; }
    static getStubConfig() { return {}; }
    getCardSize() { return 6; }
    getGridOptions() { return { columns: "full", rows: "auto" }; }
    set hass(hass) {
      const first = !this._hass;
      this._hass = hass;
      if (first) { this.render(); this.load(); }
    }
    ws(type, data = {}) { return this._hass.callWS({ type: `grocery_saver/receipts/${type}`, ...data }); }
    set(p) { Object.assign(this.s, p); this.render(); }
    toast(msg) { this.set({ toast: msg }); clearTimeout(this._t); this._t = setTimeout(() => this.set({ toast: "" }), 3500); }

    async load() {
      try {
        const r = await this.ws("list");
        this.set({ receipts: r.receipts, month: r.month, stats: r.stats, error: "" });
      } catch (e) {
        this.set({ error: `Couldn't load receipts: ${e.message || e}. Is Grocery Saver up to date?` });
      }
    }

    async open(id, withImage = false) {
      try {
        const r = await this.ws("get", { receipt_id: id, with_image: withImage });
        if (this.s.editing || this._closed === id) return;
        const patch = { view: "receipt", receipt: r, error: r.status === "failed" ? r.error : "" };
        if (withImage) patch.photo = r.image_data;
        this.set(patch);
        clearTimeout(this._poll);
        if (["reading", "comparing"].includes(r.status)) this._poll = setTimeout(() => this.open(id), 2500);
      } catch (e) { this.set({ error: e.message || String(e) }); }
    }

    async shrink(file) {
      // Big phone photos: scale so the long side is at most 2400px (keeps small print legible).
      const url = URL.createObjectURL(file);
      try {
        const img = await new Promise((ok, bad) => { const i = new Image(); i.onload = () => ok(i); i.onerror = bad; i.src = url; });
        const scale = Math.min(1, 2400 / Math.max(img.width, img.height));
        const c = document.createElement("canvas");
        c.width = Math.round(img.width * scale); c.height = Math.round(img.height * scale);
        c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
        return c.toDataURL("image/jpeg", 0.85);
      } finally { URL.revokeObjectURL(url); }
    }

    async scan(file) {
      if (!file) return;
      this.set({ busy: true, error: "", view: "list" });
      try {
        const data = await this.shrink(file);
        const r = await this.ws("scan", { image: data });
        this._closed = null;
        this.set({ busy: false, photo: data, showPhoto: false, editing: false, picked: {} });
        await this.open(r.id);
        this.load();
      } catch (e) {
        this.set({ busy: false, error: e.message || String(e) });
        this.load();
      }
    }

    async saveEdit() {
      const rows = [...this.shadowRoot.querySelectorAll("tr[data-i]")];
      const items = rows.map((tr) => ({
        i: Number(tr.dataset.i),
        name: tr.querySelector("input.n").value,
        qty: Number(tr.querySelector("input.q").value || 1),
        price: tr.querySelector("input.p").value,
      }));
      const store = this.shadowRoot.querySelector("input.store")?.value;
      const date = this.shadowRoot.querySelector("input.date")?.value;
      const total = this.shadowRoot.querySelector("input.total")?.value;
      try {
        await this.ws("update", { receipt_id: this.s.receipt.id, items, store, date, ...(total ? { total: Number(total) } : {}) });
        this.set({ editing: false });
        this.toast("Saved. Checking prices again…");
        this.open(this.s.receipt.id);
        this.load();
      } catch (e) { this.toast(e.message || String(e)); }
    }

    async addPicked() {
      const idx = Object.keys(this.s.picked).filter((k) => this.s.picked[k]).map(Number);
      if (!idx.length) return this.toast("Tick the items to add first");
      const r = await this.ws("to_list", { receipt_id: this.s.receipt.id, items: idx });
      const n = (r.added || []).length + (r.merged || []).length;
      this.set({ picked: {} });
      this.toast(`Added ${n} item${n === 1 ? "" : "s"} to your shopping list`);
    }

    async deleteReceipt() {
      if (!this.s.confirmDelete) { this.set({ confirmDelete: true }); return; }
      await this.ws("delete", { receipt_id: this.s.receipt.id });
      this.set({ view: "list", receipt: null, confirmDelete: false, photo: null });
      this.toast("Receipt deleted");
      this.load();
    }

    insights() {
      const st = this.s.stats;
      if (!st) return "";
      const w = st.week, m = st.month;
      const bar = (pct, colour) => `<div class="bar2"><div style="width:${Math.min(100, Math.max(2, pct))}%;background:${colour}"></div></div>`;
      let budget;
      if (this.s.editBudget) {
        budget = `<div class="row2"><input class="budget" type="number" min="0" step="5" value="${w.budget || ""}" placeholder="e.g. 250">
          <button class="btn small" data-savebudget>Save</button><button class="btn ghost small" data-cancelbudget>Cancel</button></div>`;
      } else if (w.budget) {
        const over = w.spend > w.budget;
        budget = `<div class="kv"><span>This week</span><b class="${over ? "bad" : ""}">${money(w.spend)} <span class="muted">of ${money(w.budget)}</span></b></div>
          ${bar(w.pct, over ? "#e8590c" : w.pct >= 80 ? "#f59f00" : "#2f9e44")}
          <div class="muted">${over ? `${money(-w.left)} over budget` : `${money(w.left)} left until Sunday`} · <a data-editbudget>change budget</a></div>`;
      } else {
        budget = `<div class="kv"><span>This week</span><b>${money(w.spend)}</b></div><div class="muted"><a data-editbudget>Set a weekly budget</a> to get a heads-up at 80% and 100%.</div>`;
      }
      const maxM = Math.max(1, ...st.months.map((x) => x.total));
      const months = st.months.map((x) => {
        const label = new Date(x.month + "-15").toLocaleDateString(undefined, { month: "short" });
        return `<div class="col"><div class="colbar"><div style="height:${Math.round(100 * x.total / maxM)}%"></div></div>
          <div class="muted">${label}</div><div class="sm">${x.total ? "$" + Math.round(x.total) : ""}</div></div>`;
      }).join("");
      const list = (rows, colourFn) => {
        const mx = Math.max(1, ...rows.map((x) => x.total));
        return rows.slice(0, 6).map((x) => `<div class="kv"><span>${esc(x.name)}</span><span>${money(x.total)}</span></div>
          ${bar(100 * x.total / mx, colourFn(x))}`).join("");
      };
      const storeCol = (x) => { const k = x.name.toLowerCase(); return k.includes("aldi") ? COLOURS.aldi : k.includes("wool") ? COLOURS.woolworths : k.includes("coles") ? COLOURS.coles : /\biga\b/.test(k) ? COLOURS.iga : "#6c757d"; };
      return `<div class="ins">
        <div class="box">${budget}</div>
        ${m.saved ? `<div class="box"><div class="kv"><span>Shopping smart this month</span><b class="${m.saved >= 0 ? "good" : "bad"}">${m.saved >= 0 ? "saved " : "cost "}${money(Math.abs(m.saved))}</b></div>
          <div class="muted">vs buying the same products at the next cheapest store</div></div>` : ""}
        ${st.months.some((x) => x.total) ? `<div class="box"><div class="h">Last 6 months</div><div class="cols">${months}</div></div>` : ""}
        ${st.by_store.length ? `<div class="box"><div class="h">This month by store</div>${list(st.by_store, storeCol)}</div>` : ""}
        ${st.by_aisle.length ? `<div class="box"><div class="h">This month by aisle</div>${list(st.by_aisle, () => "var(--gs-accent)")}</div>` : ""}
      </div>`;
    }

    async saveBudget() {
      const v = Number(this.shadowRoot.querySelector("input.budget")?.value || 0);
      await this.ws("budget", { budget: v });
      this.set({ editBudget: false });
      this.toast(v ? `Weekly budget set to ${money(v)}` : "Budget turned off");
      this.load();
    }

    listView() {
      const s = this.s, m = s.month;
      const mname = m ? new Date(m.month + "-15").toLocaleDateString(undefined, { month: "long" }) : "";
      const rows = s.receipts.map((r) => {
        const key = (r.store || "").toLowerCase().includes("aldi") ? "aldi" : (r.store || "").toLowerCase().includes("wool") ? "woolworths"
          : (r.store || "").toLowerCase().includes("coles") ? "coles" : /\biga\b/i.test(r.store || "") ? "iga" : null;
        let note = `${r.items} items`;
        const st = r.summary && Object.values(r.summary.stores || {});
        if (r.status === "failed") note = `<span class="bad">Couldn't read: ${esc(r.error || "")}</span>`;
        else if (["reading", "comparing"].includes(r.status)) note = "Checking prices…";
        else if (st && st.length) {
          note += " · " + st.map((x) => x.difference >= 0
            ? `<span class="good">${esc(x.name)} +${money(x.difference)}</span>`
            : `<span class="bad">${esc(x.name)} ${money(x.difference)}</span>`).join(" · ");
        }
        return `<div class="rc" data-open="${esc(r.id)}">
          <div class="ic" style="background:${COLOURS[key] || "#6c757d"}">${esc((r.store || "?")[0])}</div>
          <div class="b"><div class="n">${esc(r.store || "Receipt")} · ${esc(niceDate(r.date))}</div><div class="m">${note}</div></div>
          <div class="t">${money(r.total)}</div></div>`;
      }).join("");
      return `
        ${m ? `<div class="month"><div class="l">SPENT IN ${esc(mname.toUpperCase())}</div><div class="v">${money(m.spend)}</div>
          <div class="s">${m.count} receipt${m.count === 1 ? "" : "s"} scanned</div></div>` : ""}
        <button class="btn big" data-scan ${s.busy ? "disabled" : ""}><ha-icon icon="mdi:camera"></ha-icon>${s.busy ? "Reading receipt…" : "Scan a receipt"}</button>
        <input type="file" accept="image/*" hidden>
        ${s.busy ? `<div class="status"><ha-icon class="spin" icon="mdi:loading"></ha-icon>Reading your receipt. This takes about 20 seconds.</div>` : ""}
        ${s.error ? `<div class="err">${esc(s.error)}</div>` : ""}
        ${this.insights()}
        <div class="h" style="margin-top:14px">Receipts</div>
        <div class="list">${rows || `<div class="empty">No receipts yet. Snap one after your next shop and I'll check what it would have cost at the other stores.</div>`}</div>`;
    }

    receiptView() {
      const s = this.s, r = s.receipt;
      if (!r) return "";
      const busy = ["reading", "comparing"].includes(r.status);
      const sum = r.summary || {};
      const stores = Object.keys((r.items || []).reduce((acc, it) => Object.assign(acc, it.others || {}), {}));
      const verdicts = Object.entries(sum.stores || {}).map(([k, v]) => {
        const more = v.difference >= 0;
        return `<div class="vd" style="border-color:${COLOURS[k] || "#999"}">
          ${more ? "✅" : "⚠️"} <b>${esc(v.name)}</b> would have cost <b class="${more ? "good" : "bad"}">${money(Math.abs(v.difference))} ${more ? "more" : "less"}</b>
          <div class="muted">Same products only: ${v.count} item${v.count === 1 ? "" : "s"}, ${money(v.would_cost)} there vs ${money(v.you_paid)} you paid${sum.unsure ? ` · ${sum.unsure} unsure not counted` : ""}</div></div>`;
      }).join("");
      const cheaper = (sum.cheaper_elsewhere || []).slice(0, 5).map((c) => `${esc(c.name)} (${esc(c.store)}, save ${money(c.saving)})`).join(", ");
      let table;
      if (s.editing) {
        table = `<table class="edit"><tr><th>Item</th><th>Qty</th><th>Paid</th></tr>${(r.items || []).map((it, i) => `
          <tr data-i="${i}"><td><input class="n" value="${esc(it.name)}"></td><td><input class="q" type="number" min="1" value="${it.qty}"></td>
          <td><input class="p" inputmode="decimal" value="${it.price}"></td></tr>`).join("")}</table>
          <div class="edit" style="display:grid;grid-template-columns:1fr 1fr 1fr;gap:8px;margin-top:10px">
            <input class="store" value="${esc(r.store || "")}" placeholder="Store"><input class="date" type="date" value="${esc(r.date || "")}">
            <input class="total" inputmode="decimal" value="${r.total ?? ""}" placeholder="Total"></div>`;
      } else {
        table = `<table><tr><th>Item</th><th>Paid</th>${stores.map((k) => `<th style="color:${COLOURS[k]}">${NAMES[k] || k}</th>`).join("")}</tr>
          ${(r.items || []).map((it, i) => {
            const cells = stores.map((k) => {
              const o = (it.others || {})[k];
              const m = (it.maybe || {})[k];
              if (!o && m) {
                return `<td class="maybe" data-toggle="${i}" data-store="${k}" title="${esc(m.name)}">${money(m.line)}?
                  <div class="sm">${esc(m.excluded ? "not the same · tap to count" : (m.size_note || "maybe not the same"))}</div></td>`;
              }
              if (!o) return `<td class="muted">${it.skipped ? "" : busy && it.others === undefined ? "…" : "–"}</td>`;
              const win = o.line < it.price - 0.05;
              return `<td class="${win ? "win" : ""}" data-toggle="${i}" data-store="${k}" title="${esc(o.name)}">${money(o.line)}
                <div class="sm">${esc(o.size_note ? o.size_note : o.name.length > 28 ? o.name.slice(0, 26) + "…" : o.name)}</div></td>`;
            }).join("");
            return `<tr><td><input type="checkbox" class="pick" data-pick="${i}" ${s.picked[i] ? "checked" : ""}>${it.qty > 1 ? it.qty + " × " : ""}${esc(it.name)}
              <div class="sm">${esc(it.text || "")}${it.skipped ? " · " + esc(it.skipped) : ""}</div></td><td>${money(it.price)}</td>${cells}</tr>`;
          }).join("")}</table>`;
      }
      return `
        <div class="head"><button class="btn ghost small" data-back><ha-icon icon="mdi:arrow-left"></ha-icon></button>
          <div class="b"><h2>${esc(r.store || "Receipt")} · ${money(r.total)}</h2><div class="muted">${esc(niceDate(r.date))} · ${(r.items || []).length} items</div></div></div>
        ${r.status === "reading" ? `<div class="status"><ha-icon class="spin" icon="mdi:loading"></ha-icon>Reading your receipt…</div>` : ""}
        ${r.status === "comparing" ? `<div class="status"><ha-icon class="spin" icon="mdi:loading"></ha-icon>Checking each item at the other stores…</div>` : ""}
        ${r.error ? `<div class="err">${esc(r.error)}</div>` : ""}
        ${r.check && !s.editing ? `<div class="status" style="border-left:4px solid #e67700"><ha-icon icon="mdi:alert-outline" style="color:#e67700"></ha-icon>${esc(r.check)}</div>` : ""}
        ${!busy && verdicts ? `<div class="verdicts">${verdicts}</div>` : ""}
        ${!busy && cheaper ? `<div class="muted" style="margin-bottom:8px">💡 Cheaper elsewhere: ${cheaper}</div>` : ""}
        ${table}
        <div class="bar">
          ${s.editing
            ? `<button class="btn" data-save>Save and re-check</button><button class="btn ghost" data-cancel>Cancel</button>`
            : `<button class="btn small" data-add><ha-icon icon="mdi:cart-plus"></ha-icon>Add ticked to list</button>
               <button class="btn ghost small" data-watchall><ha-icon icon="mdi:eye-plus-outline"></ha-icon>Watch all</button>
               <button class="btn ghost small" data-edit><ha-icon icon="mdi:pencil"></ha-icon>Fix items</button>
               <button class="btn ghost small" data-photo><ha-icon icon="mdi:image"></ha-icon>${s.showPhoto ? "Hide photo" : "Photo"}</button>
               <button class="btn ${s.confirmDelete ? "danger" : "ghost"} small" data-delete><ha-icon icon="mdi:delete"></ha-icon>${s.confirmDelete ? "Tap again to delete" : "Delete"}</button>`}
        </div>
        ${(s.showPhoto || s.editing) && s.photo ? `<img class="photo" src="${s.photo}">` : ""}
        <div class="muted" style="margin-top:10px">Prices are each store's online price now. Green = cheaper than you paid. Grey "?" = not sure it's the same product, so it isn't counted; tap a price to count it or to mark it "not the same". Items sold by weight are only compared when the weight is on the receipt.</div>`;
    }

    render() {
      if (!this.shadowRoot) return;
      const s = this.s;
      this.shadowRoot.innerHTML = `<style>${CSS}</style><ha-card><div class="wrap">
        ${s.view === "list" ? `<div class="top"><div class="title"><ha-icon icon="mdi:receipt-text-outline"></ha-icon>${esc(this.config?.title || "Receipts")}</div></div>` : ""}
        ${s.view === "receipt" ? this.receiptView() : this.listView()}
        ${s.toast ? `<div class="toast">${esc(s.toast)}</div>` : ""}</div></ha-card>`;
      const $ = (q) => this.shadowRoot.querySelector(q);
      const on = (q, fn) => this.shadowRoot.querySelectorAll(q).forEach((el) => el.addEventListener("click", fn));
      const input = $("input[type=file]");
      on("[data-scan]", () => input && input.click());
      if (input) input.addEventListener("change", () => this.scan(input.files[0]));
      on("[data-open]", (e) => { this._closed = null; this.set({ photo: null, showPhoto: false, editing: false, picked: {}, confirmDelete: false }); this.open(e.currentTarget.dataset.open); });
      on("[data-back]", () => { clearTimeout(this._poll); this._closed = this.s.receipt && this.s.receipt.id; this.set({ view: "list", receipt: null, confirmDelete: false, error: "" }); this.load(); });
      on("[data-edit]", async () => { if (!this.s.photo) await this.open(this.s.receipt.id, true); this.set({ editing: true }); });
      on("[data-cancel]", () => this.set({ editing: false }));
      on("[data-save]", () => this.saveEdit());
      on("[data-add]", () => this.addPicked());
      on("[data-delete]", () => this.deleteReceipt());
      on("[data-editbudget]", () => this.set({ editBudget: true }));
      on("[data-cancelbudget]", () => this.set({ editBudget: false }));
      on("[data-savebudget]", () => this.saveBudget());
      on("[data-watchall]", async () => {
        const r = await this.ws("watch", { receipt_id: this.s.receipt.id });
        const n = (r.added || []).length;
        this.toast(n ? `Watching ${n} more item${n === 1 ? "" : "s"}. Deals show on the Groceries page.` : "Already watching all of these");
      });
      on("[data-toggle]", async (e) => {
        const el = e.currentTarget;
        try {
          const r = await this.ws("toggle_match", { receipt_id: this.s.receipt.id, index: Number(el.dataset.toggle), store: el.dataset.store });
          this.set({ receipt: r });
        } catch (err) { this.toast(err.message || String(err)); }
      });
      on("[data-photo]", () => { if (!this.s.photo) this.open(this.s.receipt.id, true).then(() => this.set({ showPhoto: true })); else this.set({ showPhoto: !this.s.showPhoto }); });
      this.shadowRoot.querySelectorAll("[data-pick]").forEach((el) =>
        el.addEventListener("change", () => { this.s.picked[el.dataset.pick] = el.checked; }));
    }
  }

  if (!customElements.get("grocery-saver-receipts-card")) {
    customElements.define("grocery-saver-receipts-card", GrocerySaverReceiptsCard);
    window.customCards = window.customCards || [];
    window.customCards.push({
      type: "grocery-saver-receipts-card",
      name: "Grocery Saver receipts",
      description: "Scan grocery receipts, keep them, and see what they'd cost at other supermarkets.",
    });
  }
})();
