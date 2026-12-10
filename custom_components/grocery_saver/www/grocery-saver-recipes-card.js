/* Grocery Saver recipes card.
 * Your family recipes plus recipes found online, with "add ingredients to the
 * shopping list" so Grocery Saver can price them.
 * type: custom:grocery-saver-recipes-card
 */
(() => {
  const esc = (s) =>
    String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const mins = (m) => (!m ? "" : m < 60 ? `${m} min` : `${Math.floor(m / 60)} h${m % 60 ? ` ${m % 60} min` : ""}`);
  const CATS = [["Breakfast", "🥞"], ["Lunch", "🥪"], ["Dinner", "🍲"], ["Dessert", "🍰"], ["Baking", "🧁"], ["Snacks", "🥨"], ["Sides", "🥗"], ["Drinks", "🥤"]];
  const catIcon = (c) => (CATS.find(([n]) => n === c) || [0, "🍽️"])[1];
  const iso = (d) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
  const monday = (d) => { const x = new Date(d); x.setHours(12, 0, 0, 0); x.setDate(x.getDate() - ((x.getDay() + 6) % 7)); return x; };
  const addDays = (d, n) => { const x = new Date(d); x.setDate(x.getDate() + n); return x; };
  const inWeek = (d, wk) => !!d && d >= wk && d <= iso(addDays(new Date(wk + "T12:00"), 6));
  const budgetSpan = (from, days) => {
    const a = new Date(from + "T12:00"), b = addDays(a, days - 1);
    const f = (x) => x.toLocaleDateString(undefined, { weekday: "short", day: "numeric" });
    return days === 1 ? f(a) : `${f(a)} – ${f(b)}`;
  };
  const money = (n) => (n == null ? "" : `$${Number(n).toFixed(2)}`);
  const stars = (n, attr) => [1, 2, 3, 4, 5].map((i) => `<span class="star ${i <= (n || 0) ? "on" : ""}" ${attr ? `${attr}="${i}"` : ""}>★</span>`).join("");
  const MEALS = [["Breakfast", "🥞"], ["Lunch", "🥪"], ["Dinner", "🍲"]];
  const q = encodeURIComponent;
  const ORDER_APPS = [
    ["Uber Eats", (n) => `https://www.ubereats.com/au/search?q=${q(n)}`],
    ["Menulog", () => "https://www.menulog.com.au/area/2200-bankstown"],
    ["DoorDash", (n) => `https://www.doordash.com/search/store/${q(n)}/`],
  ];
  // "bake for 40 minutes", "simmer 1-2 hours", "rest 10 mins"
  const timersIn = (text) => {
    const out = [];
    const re = /(\d+(?:\.\d+)?)(?:\s*(?:-|–|to)\s*(\d+(?:\.\d+)?))?\s*(hours?|hrs?|minutes?|mins?)\b/gi;
    let m;
    while ((m = re.exec(text))) {
      const n = Number(m[2] || m[1]);
      const secs = /^h/i.test(m[3]) ? n * 3600 : n * 60;
      if (secs > 0 && secs <= 12 * 3600 && !out.some((t) => t.secs === secs)) out.push({ secs, label: m[0] });
    }
    return out;
  };
  const clock = (secs) => { secs = Math.max(0, Math.round(secs)); const h = Math.floor(secs / 3600); const m = Math.floor((secs % 3600) / 60); const s2 = secs % 60;
    return h ? `${h}:${String(m).padStart(2, "0")}:${String(s2).padStart(2, "0")}` : `${m}:${String(s2).padStart(2, "0")}`; };
  const safeUrl = (u) => (/^https?:\/\//i.test(u || "") || /^\/grocery_saver_photos\/[\w.-]+$/.test(u || "") ? u : "");

  const CSS = `
  :host { display:block; }
  ha-card { overflow:hidden; }
  .wrap { padding:16px; }
  .top { display:flex; align-items:center; gap:12px; margin-bottom:12px; flex-wrap:wrap; }
  .title { font-size:22px; font-weight:600; flex:1; display:flex; align-items:center; gap:8px; }
  .title ha-icon { color: var(--gs-accent); }
  .tabs { display:flex; flex-wrap:wrap; gap:6px; background: var(--secondary-background-color); padding:4px; border-radius:999px; }
  .tab { border:0; background:none; padding:7px 14px; border-radius:999px; cursor:pointer; color: var(--primary-text-color); font: inherit; font-size:14px; }
  .tab.on { background: var(--card-background-color); box-shadow: 0 1px 3px rgba(0,0,0,.15); font-weight:600; }
  input, textarea, select { font: inherit; color: var(--primary-text-color); background: var(--secondary-background-color);
    border:1px solid var(--divider-color); border-radius:10px; padding:10px 12px; box-sizing:border-box; width:100%; }
  textarea { min-height:140px; resize:vertical; line-height:1.45; }
  label { font-size:13px; color: var(--secondary-text-color); display:block; margin:10px 0 4px; }
  .row { display:flex; gap:10px; align-items:center; }
  .row > * { flex:1; }
  .btn { border:0; border-radius:10px; padding:10px 16px; cursor:pointer; font: inherit; font-weight:600;
    background: var(--gs-accent); color: #fff; display:inline-flex; align-items:center; gap:6px; justify-content:center; white-space:nowrap; }
  .btn.ghost { background: var(--secondary-background-color); color: var(--primary-text-color); }
  .btn.danger { background: var(--error-color, #db4437); }
  .btn:disabled { opacity:.5; cursor:default; }
  .btn ha-icon { --mdc-icon-size:18px; }
  .chips { display:flex; gap:6px; flex-wrap:wrap; margin:10px 0; }
  .chip { border:1px solid var(--divider-color); background:none; border-radius:999px; padding:4px 10px; font-size:13px; cursor:pointer; color: var(--primary-text-color); font-family: inherit; }
  .chip.on { background: var(--gs-accent); border-color: var(--gs-accent); color:#fff; }
  .grid { display:grid; grid-template-columns: repeat(auto-fill, minmax(170px, 1fr)); gap:12px; }
  .tile { background: var(--secondary-background-color); border-radius:14px; overflow:hidden; cursor:pointer; position:relative; display:flex; flex-direction:column; }
  .tile:hover { box-shadow: 0 2px 10px rgba(0,0,0,.18); }
  .tile .pic { aspect-ratio: 4/3; background: var(--divider-color) center/cover no-repeat; display:flex; align-items:center; justify-content:center; }
  .tile .pic ha-icon { --mdc-icon-size:44px; color: var(--secondary-text-color); opacity:.6; }
  .tile .body { padding:8px 10px 10px; }
  .tile .name { font-weight:600; font-size:15px; line-height:1.25; }
  .tile .meta { font-size:12px; color: var(--secondary-text-color); margin-top:4px; }
  .badge { position:absolute; top:8px; left:8px; background: rgba(0,0,0,.6); color:#fff; font-size:11px; padding:3px 8px; border-radius:999px; display:flex; align-items:center; gap:3px; }
  .badge ha-icon { --mdc-icon-size:13px; }
  .gf-box { border-left:4px solid #c9a227; }
  .gf-box .gf-line { font-size:14px; margin:4px 0; }
  .gf-box .gf-line b { font-weight:600; }
  .chip.gf.on { background:#c9a227; border-color:#c9a227; }
  .fav { position:absolute; top:6px; right:8px; color:#ffca28; --mdc-icon-size:20px; filter: drop-shadow(0 1px 2px rgba(0,0,0,.6)); }
  .empty { text-align:center; padding:30px 10px; color: var(--secondary-text-color); }
  .empty > ha-icon { --mdc-icon-size:48px; display:block; margin:0 auto 8px; opacity:.5; }
  .photo-pick { display:flex; gap:12px; align-items:center; flex-wrap:wrap; margin-bottom:8px; }
  .photo-prev { width:120px; height:90px; border-radius:12px; background: var(--divider-color) center/cover no-repeat; display:flex; align-items:center; justify-content:center; color: var(--secondary-text-color); }
  .photo-prev.busy { opacity:.5; }
  .photo-btns { display:flex; gap:8px; flex-wrap:wrap; }
  .hero { border-radius:14px; aspect-ratio: 16/7; background: var(--divider-color) center/cover no-repeat; margin-bottom:12px; }
  h2 { margin:4px 0 4px; font-size:24px; }
  h3.cat { margin:16px 0 8px; }
  select { appearance:auto; }
  h3 { margin:18px 0 8px; font-size:17px; display:flex; align-items:center; gap:8px; }
  .sub { color: var(--secondary-text-color); font-size:14px; }
  .facts { display:flex; gap:14px; flex-wrap:wrap; margin:10px 0; font-size:14px; }
  .facts span { display:flex; align-items:center; gap:4px; }
  .facts ha-icon { --mdc-icon-size:18px; color: var(--gs-accent); }
  .cols { display:grid; grid-template-columns: minmax(0,1fr) minmax(0,1.4fr); gap:20px; }
  @media (max-width: 700px) { .cols { grid-template-columns: 1fr; } }
  .ing { display:flex; gap:10px; align-items:flex-start; padding:7px 0; border-bottom:1px solid var(--divider-color); cursor:pointer; }
  .ing input { width:18px; height:18px; flex:0 0 18px; margin-top:2px; accent-color: var(--gs-accent); }
  .ing .item { font-size:12px; color: var(--secondary-text-color); }
  .ing.off .line { color: var(--secondary-text-color); text-decoration: line-through; }
  .step { display:flex; gap:12px; padding:8px 0; line-height:1.5; }
  .step .n { flex:0 0 28px; height:28px; border-radius:50%; background: var(--gs-accent); color:#fff; display:flex; align-items:center; justify-content:center; font-weight:700; font-size:14px; }
  .step.head { font-weight:700; padding-top:14px; }
  .step.done { opacity:.45; }
  .serv { display:inline-flex; align-items:center; gap:6px; background: var(--secondary-background-color); border-radius:999px; padding:2px; }
  .serv button { border:0; background: var(--card-background-color); width:30px; height:30px; border-radius:50%; cursor:pointer; font-size:18px; color: var(--primary-text-color); }
  .actions { display:flex; gap:8px; flex-wrap:wrap; margin-top:12px; }
  .notes { background: var(--secondary-background-color); border-left:4px solid var(--gs-accent); padding:10px 12px; border-radius:8px; white-space:pre-wrap; }
  .toast { position:sticky; bottom:8px; margin:12px auto 0; background: var(--primary-text-color); color: var(--card-background-color); padding:10px 14px; border-radius:10px; width:fit-content; max-width:90%; font-size:14px; }
  .err { color: var(--error-color, #db4437); margin:8px 0; }
  .box { background: var(--secondary-background-color); border-radius:14px; padding:14px; margin-bottom:14px; }
  .box h3 { margin-top:0; }
  .hint { font-size:13px; color: var(--secondary-text-color); margin-top:6px; }
  .spin { display:inline-block; width:16px; height:16px; border:2px solid currentColor; border-right-color:transparent; border-radius:50%; animation: s .8s linear infinite; }
  @keyframes s { to { transform: rotate(360deg); } }
  .toggle { display:flex; align-items:center; gap:8px; margin-top:12px; cursor:pointer; font-size:14px; }
  .toggle input { width:18px; height:18px; accent-color: var(--gs-accent); }
  a { color: var(--gs-accent); }
  .star { font-size:22px; color: var(--divider-color); cursor:pointer; padding:0 1px; }
  .star.on { color:#ffb300; }
  .stars.big .star { font-size:34px; }
  .stars { margin:4px 0 6px; }
  .log { padding:6px 0; border-bottom:1px solid var(--divider-color); }
  .cost-row { display:flex; gap:8px; padding:4px 0; font-size:14px; border-bottom:1px solid var(--divider-color); }
  .cost-row span:first-child { flex:1; }
  .plan-nav { margin-bottom:6px; }
  .slot .sc { font-size:11px; color: var(--secondary-text-color); margin-top:2px; }
  .week-cost { margin-top:10px; font-size:14px; padding:8px 12px; border-radius:10px; background: var(--secondary-background-color); }
  .week-cost.over { background: rgba(219,68,55,.15); }
  .bud-row { align-items:flex-end; flex-wrap:wrap; justify-content:flex-start; gap:28px; }
  .bud-row > label { flex:0 0 auto; }
  .bud-row .serv b { min-width:22px; text-align:center; font-size:18px; color: var(--primary-text-color); }
  .bud-row label { display:flex; flex-direction:column; gap:4px; font-size:13px; color: var(--secondary-text-color); }
  .money-in { display:flex; align-items:center; gap:4px; font-size:18px; color: var(--primary-text-color); }
  .money-in input { width:110px; font-size:18px; }
  .cost-row { align-items:center; }
  .swap-btn { border:1px solid var(--divider-color); background:none; color: var(--gs-accent); border-radius:999px; padding:3px 10px; cursor:pointer; font-size:12px; flex:0 0 auto; }
  .swap { background: var(--card-background-color); border-radius:10px; padding:4px 8px 8px; margin:4px 0 8px; max-height:300px; overflow:auto; }
  .swap-opt { display:flex; justify-content:space-between; gap:8px; font-size:14px; }
  .swap-opt.dear > span:last-child { color: var(--error-color, #db4437); }
  .bud-bar { height:10px; border-radius:999px; background: var(--divider-color); overflow:hidden; }
  .bud-bar span { display:block; height:100%; background:#43a047; border-radius:999px; }
  .bud-bar.over span { background:#db4437; }
  .week { display:grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap:10px; margin-top:12px; }
  .day { background: var(--secondary-background-color); border-radius:12px; padding:8px; display:flex; flex-direction:column; gap:6px; }
  .day.today { outline:2px solid var(--gs-accent); }
  .dname { font-weight:700; font-size:14px; }
  .slot { border-radius:10px; min-height:44px; display:flex; align-items:center; gap:8px; padding:4px; position:relative; cursor:pointer; }
  .slot.empty { border:1px dashed var(--divider-color); justify-content:center; }
  .slot.filled { background: var(--card-background-color); }
  .slot .thumb { flex:0 0 40px; height:40px; border-radius:8px; background: var(--divider-color) center/cover; display:flex; align-items:center; justify-content:center; }
  .slot .sname { font-size:13px; line-height:1.2; flex:1; padding-right:16px; }
  .slot .x { position:absolute; top:2px; right:2px; border:0; background:none; cursor:pointer; color: var(--secondary-text-color); font-size:12px; }
  .slot.takeaway { background: linear-gradient(135deg, rgba(232,116,59,.22), var(--card-background-color) 70%); }
  .slot.takeaway .thumb { font-size:24px; background: rgba(232,116,59,.18); }
  .slot .tag { font-size:11px; color: var(--gs-accent); font-weight:700; text-transform:uppercase; letter-spacing:.04em; }
  .ta-chips { display:flex; gap:6px; flex-wrap:wrap; margin:6px 0 4px; }
  .ta-chips .chip { padding:6px 11px; font-size:14px; }
  .ta-row { display:flex; align-items:center; gap:8px; padding:6px 0; border-bottom:1px solid var(--divider-color); font-size:14px; }
  .ta-row span.n { flex:1; }
  .ta-row button { border:0; background:none; cursor:pointer; color: var(--secondary-text-color); font-size:14px; }
  a.btn { text-decoration:none; display:inline-flex; align-items:center; gap:6px; }
  .pick-list { max-height:260px; overflow:auto; margin-top:8px; }
  .pick { padding:8px 6px; border-bottom:1px solid var(--divider-color); cursor:pointer; }
  .pick:hover { background: var(--card-background-color); }
  .cook { position:fixed; inset:0; z-index:9999; background: var(--card-background-color, #fff); color: var(--primary-text-color); display:flex; flex-direction:column; padding:16px 20px; box-sizing:border-box; }
  .cook-top { display:flex; align-items:center; gap:10px; flex-wrap:wrap; font-size:18px; }
  .cook-body { flex:1; display:flex; gap:24px; align-items:center; overflow:auto; }
  .cook-step { font-size: clamp(22px, 4.2vw, 48px); line-height:1.35; flex:1; }
  .cook-ing { flex:0 0 32%; font-size: clamp(14px, 1.8vw, 22px); line-height:1.5; max-height:100%; overflow:auto; border-right:1px solid var(--divider-color); padding-right:16px; }
  .cook-nav { display:flex; gap:12px; justify-content:space-between; padding-top:10px; }
  .btn.big { font-size:22px; padding:16px 30px; flex:1; }
  .cook-timers { display:flex; gap:8px; flex-wrap:wrap; margin:10px 0; }
  .ctimer { background: var(--secondary-background-color); border-radius:999px; padding:6px 12px; font-size:18px; }
  .ctimer button { border:0; background:none; cursor:pointer; color: var(--secondary-text-color); }
  .ctimer.ring { background:#e53935; color:#fff; animation: pulse 1s infinite; }
  @keyframes pulse { 50% { opacity:.6; } }
  .back { cursor:pointer; color: var(--secondary-text-color); display:inline-flex; align-items:center; gap:4px; margin-bottom:8px; font-size:14px; }
  `;

  class GrocerySaverRecipesCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this.s = {
        view: "list", recipes: [], loaded: false, filter: "", cat: "", onlyFamily: false,
        gf: localStorage.getItem("gs_recipes_gf") === "1",
        recipe: null, online: false, servings: null, rows: [], done: {},
        query: "", results: [], searching: false, importUrl: "", importing: false,
        draft: null, toast: "", error: "", busy: false,
        haveText: localStorage.getItem("gs_recipes_have") || "", makeCat: "", basics: true, makeOnline: true,
        making: false, made: null, have: null,
        weekStart: iso(monday(new Date())), plan: null, planBusy: false, picker: null, pickFilter: "",
        takeaway: null, takeawayEdit: false, taEditId: null, orderFor: null,
        budgetForm: false, budgetBusy: false, budgetResult: null, budgetSaved: null, budgetDraft: null, budgetDays: null, budgetLast: null, swapFor: null, groceryBudget: 0, budgetPeople: null,
        weekList: null, cost: null, costing: false, cookedForm: false, planForm: false, scanning: false,
        cook: null, timers: [],
      };
    }

    setConfig(config) {
      this.config = { title: "Recipes", accent: "#e8743b", ...config };
    }

    static getStubConfig() { return { title: "Recipes" }; }
    getCardSize() { return 8; }
    getGridOptions() { return { columns: "full", rows: "auto" }; }

    connectedCallback() {
      this._key = (e) => {
        if (!this.s.cook) return;
        if (e.key === "ArrowRight" || e.key === " ") { e.preventDefault(); this.cookGo(1); }
        if (e.key === "ArrowLeft") this.cookGo(-1);
        if (e.key === "Escape") this.cookClose();
      };
      window.addEventListener("keydown", this._key);
    }

    disconnectedCallback() {
      window.removeEventListener("keydown", this._key);
      clearInterval(this._tick);
    }

    set hass(hass) {
      const first = !this._hass;
      this._hass = hass;
      if (first) { this.render(); this.load(); }
    }

    async ws(type, data = {}) {
      return this._hass.callWS({ type: `grocery_saver/recipes/${type}`, ...data });
    }

    set(patch) { Object.assign(this.s, patch); this.render(); }

    toast(msg) {
      this.set({ toast: msg });
      clearTimeout(this._t);
      this._t = setTimeout(() => this.set({ toast: "" }), 3500);
    }

    async load() {
      try {
        const r = await this.ws("list");
        this.set({ recipes: r.recipes, loaded: true });
      } catch (e) {
        this.set({ loaded: true, error: `Couldn't load recipes: ${e.message || e}. Is Grocery Saver up to date?` });
      }
    }

    async openSaved(id, fromMake = false) {
      if (!fromMake) this.s.have = null;
      try {
        const recipe = await this.ws("get", { recipe_id: id });
        await this.show(recipe, false);
      } catch (e) { this.toast(e.message || String(e)); }
    }

    async openOnline(result, fromMake = false) {
      if (!fromMake) this.s.have = null;
      try {
        this.set({ busy: true });
        const recipe = result.partial || !result.ingredients?.length
          ? await this.ws("online_recipe", { online_id: result.online_id }) : result;
        await this.show(recipe, true);
      } catch (e) { this.toast(e.message || String(e)); }
      this.set({ busy: false });
    }

    async show(recipe, online) {
      this.s.done = {};
      this.s.cost = null; this.s.cookedForm = false; this.s.planForm = false;
      this.s.servings = recipe.servings || null;
      this.set({ recipe, online, view: "detail" });
      await this.loadRows();
      this.shadowRoot.querySelector(".wrap")?.scrollIntoView({ block: "start", behavior: "smooth" });
    }

    async loadRows() {
      const r = await this.ws("shopping_preview", { recipe: this.s.recipe, servings: this.s.servings || null,
        ...(this.s.have ? { have: this.s.have } : {}) });
      this.set({ rows: r.items });
    }

    async addToList() {
      const items = this.s.rows.filter((r) => r.include).map((r) => r.item);
      if (!items.length) return this.toast("Tick the ingredients you need first");
      try {
        this.set({ busy: true });
        const res = await this.ws("add_to_list", { items, recipe_name: this.s.recipe.name });
        const merged = res.merged ? `, ${res.merged} already on it` : "";
        this.toast(`🛒 Added ${res.added} to the shopping list${merged}`);
      } catch (e) { this.toast(e.message || String(e)); }
      this.set({ busy: false });
    }

    async saveRecipe(recipe, family) {
      try {
        const saved = await this.ws("save", { recipe: { ...recipe, family: family ?? recipe.family } });
        await this.load();
        this.toast(`Saved "${saved.name}"`);
        await this.show(saved, false);
      } catch (e) { this.set({ error: e.message || String(e) }); }
    }

    async search() {
      const q = this.s.query.trim();
      if (!q) return;
      this.set({ searching: true, error: "", results: [] });
      try {
        const r = await this.ws("search_online", { query: q });
        this.set({ results: r.results, searching: false });
      } catch (e) { this.set({ searching: false, error: e.message || String(e) }); }
    }

    async importUrl() {
      const url = this.s.importUrl.trim();
      if (!url) return;
      this.set({ importing: true, error: "" });
      try {
        const recipe = await this.ws("import_url", { url });
        this.set({ importing: false, importUrl: "" });
        if (recipe.saved_id) {
          this.toast("You already have this one");
          return this.openSaved(recipe.saved_id);
        }
        await this.show(recipe, true);
      } catch (e) { this.set({ importing: false, error: e.message || String(e) }); }
    }

    haveList() {
      return this.s.haveText.split(/[,\n]+/).map((x) => x.trim()).filter(Boolean);
    }

    async whatCanIMake() {
      const have = this.haveList();
      if (!have.length) return this.set({ error: "Type a few things you have, separated by commas" });
      localStorage.setItem("gs_recipes_have", this.s.haveText);
      this.set({ making: true, error: "", made: null });
      try {
        const res = await this.ws("what_can_i_make", { have, category: this.s.makeCat || null,
          online: this.s.makeOnline, basics: this.s.basics, gluten_free: this.s.gf });
        this.set({ making: false, made: res });
      } catch (e) { this.set({ making: false, error: e.message || String(e) }); }
    }

    matchTile(r, online) {
      const done = !r.missing.length;
      return `<div class="tile" data-make-${online ? "online" : "open"}="${esc(online ? r.online_id : r.id)}">
        <div class="pic" style="${safeUrl(r.image) ? `background-image:url('${esc(safeUrl(r.image))}')` : ""}">${safeUrl(r.image) ? "" : '<ha-icon icon="mdi:silverware-fork-knife"></ha-icon>'}</div>
        <div class="badge" style="background:${done ? "#2e7d32" : "rgba(0,0,0,.65)"}">${done ? "✓ You have everything" : `${r.missing.length} missing`}</div>
        <div class="body"><div class="name">${esc(r.name)}</div>
          <div class="meta">${catIcon(r.category)} ${esc(r.category || "")} · uses ${r.have_count} of yours</div>
          ${r.missing.length ? `<div class="meta">Need: ${esc(r.missing.slice(0, 5).join(", "))}${r.missing.length > 5 ? "…" : ""}</div>` : ""}
        </div></div>`;
    }

    renderMake() {
      const s = this.s;
      const types = [["", "Any"], ["meal", "🍲 Meal"], ["Breakfast", "🥞 Breakfast"], ["Lunch", "🥪 Lunch"], ["Dinner", "🍽️ Dinner"],
        ["dessert", "🍰 Dessert"], ["Snacks", "🥨 Snack"], ["Sides", "🥗 Side"], ["Drinks", "🥤 Drink"]];
      const m = s.made;
      return `
        <div class="box">
          <h3><ha-icon icon="mdi:fridge-outline"></ha-icon>What have you got?</h3>
          <textarea data-keep="have" data-input="haveText" style="min-height:70px" placeholder="chicken, potatoes, onion, rice, tomatoes">${esc(s.haveText)}</textarea>
          <div class="actions" style="margin-top:6px"><button class="btn ghost" data-bought><ha-icon icon="mdi:cart-check"></ha-icon>Use what I've bought lately</button>
            ${s.haveText ? `<button class="btn ghost" data-clear-have><ha-icon icon="mdi:close"></ha-icon>Clear</button>` : ""}</div>
          <div class="chips">${types.map(([v, l]) => `<button class="chip ${s.makeCat === v ? "on" : ""}" data-make-cat="${v}">${l}</button>`).join("")}</div>
          <label class="toggle"><input type="checkbox" data-basics ${s.basics ? "checked" : ""}> I have the basics (oil, butter, flour, sugar, eggs, milk, garlic, spices)</label>
          <label class="toggle"><input type="checkbox" data-online-toggle ${s.makeOnline ? "checked" : ""}> Also search online recipes</label>
          <label class="toggle"><input type="checkbox" data-gf ${s.gf ? "checked" : ""}> 🌾 Gluten-free only</label>
          <div class="actions"><button class="btn" data-make ${s.making ? "disabled" : ""}>${s.making ? '<span class="spin"></span> Looking…' : '<ha-icon icon="mdi:chef-hat"></ha-icon>Find recipes I can make'}</button></div>
        </div>
        ${s.error ? `<div class="err">${esc(s.error)}</div>` : ""}
        ${m ? `
          ${m.saved.length ? `<h3 class="cat">📖 From my recipes <span class="sub">${m.saved.length}</span></h3>
            <div class="grid">${m.saved.map((r) => this.matchTile(r, false)).join("")}</div>` : ""}
          ${m.online.length ? `<h3 class="cat">🌐 Online <span class="sub">${m.online.length}</span></h3>
            <div class="grid">${m.online.map((r) => this.matchTile(r, true)).join("")}</div>` : ""}
          ${!m.saved.length && !m.online.length ? `<div class="empty">Nothing found. Try fewer or more common ingredients, or a different type.</div>` : ""}
          ${m.errors && m.errors.length ? `<div class="hint">Online search had trouble: ${esc(m.errors[0])}</div>` : ""}` : ""}`;
    }

    edit(recipe) {
      const r = recipe || { family: true, servings: 4 };
      this.set({
        view: "edit", error: "",
        draft: {
          ...r,
          ingredients: (r.ingredients || []).join("\n"),
          steps: (r.steps || []).join("\n"),
          tags: (r.tags || []).join(", "),
        },
      });
    }

    async saveDraft() {
      const recipe = this.readDraft();
      if (!recipe.name) return this.set({ error: "Give the recipe a name" });
      delete recipe.saved; delete recipe.partial; delete recipe.saved_id;
      await this.saveRecipe(recipe);
    }

    // Copy what's typed in the editor into the draft, so a redraw keeps it.
    readDraft() {
      const root = this.shadowRoot;
      const v = (n) => root.querySelector(`[name="${n}"]`)?.value ?? "";
      const recipe = {
        ...(this.s.draft || {}),
        name: v("name").trim(), author: v("author"), description: v("description"),
        servings: Number(v("servings")) || null, prep_minutes: Number(v("prep")) || null,
        cook_minutes: Number(v("cook")) || null, tags: v("tags"), image: v("image").trim(),
        ingredients: v("ingredients"), steps: v("steps"), notes: v("notes"),
        category: v("category"),
        family: root.querySelector('[name="family"]')?.checked || false,
      };
      const gf = root.querySelector('[name="gluten_free"]');
      // A new recipe left unticked: let the name and tags decide ("GF brownies").
      if (gf) recipe.gluten_free = gf.checked ? true : (this.s.draft?.id || this.s.draft?.gluten_free === false ? false : null);
      this.s.draft = { ...recipe };
      return recipe;
    }

    async deleteRecipe() {
      const r = this.s.recipe;
      if (this._confirm !== r.id) {
        this._confirm = r.id;
        this.toast("Tap Delete again to remove this recipe");
        setTimeout(() => (this._confirm = null), 4000);
        return;
      }
      await this.ws("delete", { recipe_id: r.id });
      await this.load();
      this.toast(`Deleted "${r.name}"`);
      this.set({ view: "list", recipe: null });
    }

    toggleGf() {
      const gf = !this.s.gf;
      localStorage.setItem("gs_recipes_gf", gf ? "1" : "0");
      this.set({ gf, made: null });
    }

    gfChip() {
      return `<button class="chip gf ${this.s.gf ? "on" : ""}" data-gf>🌾 Gluten-free only</button>`;
    }

    async addGfStarters() {
      this.set({ gfAdding: true });
      try {
        const r = await this.ws("gluten_free_starters", {});
        this.toast(r.added.length ? `🌾 Added ${r.added.length} gluten-free recipe${r.added.length === 1 ? "" : "s"}${r.failed.length ? ` (${r.failed.length} sites didn't load)` : ""}`
          : r.failed.length ? "Couldn't reach the recipe site. Try again later." : "You already have all of them");
        await this.load();
      } catch (e) { this.toast(e.message || String(e)); }
      this.set({ gfAdding: false });
    }

    async markGlutenFree() {
      const r = await this.ws("gluten_free", { recipe_id: this.s.recipe.id, gluten_free: !this.s.recipe.gluten_free });
      this.set({ recipe: r });
      this.toast(r.gluten_free ? "🌾 Marked gluten-free" : "No longer marked gluten-free");
      this.load();
    }

    renderGluten(r) {
      if (this.s.online || !r.id) return "";
      const flags = r.gluten_check || [];
      const lines = flags.map((f) => `<div class="gf-line">⚠️ <b>${esc(f.line)}</b> → ${esc(f.swap)}</div>`).join("");
      if (r.gluten_free) {
        return flags.length ? `<div class="box gf-box"><h3>🌾 Check these are gluten-free</h3>${lines}
          <div class="hint">These usually have gluten. Buy the gluten-free version, or use the swap.</div></div>` : "";
      }
      if (!flags.length) {
        return `<div class="box gf-box"><h3>🌾 Could be gluten-free</h3>
          <div class="hint" style="margin-top:0">Nothing in the ingredients usually has gluten. Check labels on sauces and stock, then mark it so it shows up in gluten-free plans.</div>
          <div class="actions"><button class="btn ghost" data-mark-gf>🌾 Mark gluten-free</button></div></div>`;
      }
      if (flags.length <= 5) {
        return `<div class="box gf-box"><h3>🌾 Make it gluten-free</h3>${lines}
          <div class="hint">Swap these, then edit the recipe and tick Gluten-free.</div></div>`;
      }
      return "";
    }

    async favourite() {
      const r = await this.ws("favourite", { recipe_id: this.s.recipe.id, favourite: !this.s.recipe.favourite });
      this.set({ recipe: { ...r, gluten_check: this.s.recipe.gluten_check } });
      this.load();
    }

    // ---------- cook mode: one big step at a time, with timers
    async cookMode() {
      this.s.cook = { i: 0, showIng: false };
      try { this._lock = await navigator.wakeLock.request("screen"); } catch (e) { this._lock = null; }
      this.render();
    }

    async cookClose() {
      this.s.cook = null;
      if (this._lock) { try { await this._lock.release(); } catch (e) { /* already released */ } this._lock = null; }
      this.render();
    }

    cookSteps() {
      return (this.s.recipe?.steps || []).filter((st) => !(/:$/.test(st) && st.length < 60));
    }

    cookGo(delta) {
      const n = this.cookSteps().length;
      this.s.cook.i = Math.max(0, Math.min(n - 1, this.s.cook.i + delta));
      this.render();
    }

    startTimer(secs, label) {
      this.s.timers.push({ id: Math.random().toString(36).slice(2), end: Date.now() + secs * 1000, label, done: false });
      this.tick();
      this.render();
    }

    tick() {
      clearInterval(this._tick);
      if (!this.s.timers.length) return;
      this._tick = setInterval(() => {
        let changed = false;
        for (const t of this.s.timers) {
          const left = (t.end - Date.now()) / 1000;
          const el = this.shadowRoot.querySelector(`[data-timer-left="${t.id}"]`);
          if (el) el.textContent = t.done ? "Done!" : clock(left);
          if (!t.done && left <= 0) { t.done = true; changed = true; this.alarm(t); }
        }
        if (changed) this.render();
      }, 1000);
    }

    alarm(t) {
      this.toast(`⏰ ${t.label} is up!`);
      try { navigator.vibrate?.([400, 200, 400, 200, 400]); } catch (e) { /* no vibration */ }
      try {
        const ctx = new (window.AudioContext || window.webkitAudioContext)();
        for (let i = 0; i < 6; i++) {
          const o = ctx.createOscillator(); const g = ctx.createGain();
          o.frequency.value = i % 2 ? 660 : 880; o.connect(g); g.connect(ctx.destination);
          g.gain.setValueAtTime(0.25, ctx.currentTime + i * 0.35);
          o.start(ctx.currentTime + i * 0.35); o.stop(ctx.currentTime + i * 0.35 + 0.25);
        }
      } catch (e) { /* no audio */ }
    }

    stopTimer(id) {
      this.s.timers = this.s.timers.filter((t) => t.id !== id);
      this.tick();
      this.render();
    }

    // ---------- meal plan
    async loadPlan() {
      if (this._planLoading) return;
      this._planLoading = true;
      try {
        const r = await this.ws("plan", { start: this.s.weekStart, days: 7 });
        this.set({ plan: r.days, budgetSaved: r.budget || null, groceryBudget: r.grocery_budget || 0 });
      } catch (e) { this.set({ plan: [], error: e.message || String(e) }); }
      this._planLoading = false;
    }

    async planSet(date, meal, recipe_id, note, takeaway_id) {
      try {
        await this.ws("plan_set", { date, meal, recipe_id: recipe_id || null, note: note || null, takeaway_id: takeaway_id || null });
      } catch (e) { this.toast(e.message || String(e)); return; }
      this.s.picker = null; this.s.orderFor = null; this.s.takeawayEdit = false;
      await this.loadPlan();
    }

    async loadTakeaway() {
      if (this._taLoading) return;
      this._taLoading = true;
      try { this.set({ takeaway: (await this.ws("takeaway")).places }); }
      catch (e) { this.set({ takeaway: [] }); }
      this._taLoading = false;
    }

    async saveTakeaway() {
      const root = this.shadowRoot;
      const v = (n) => root.querySelector(`[name="ta-${n}"]`)?.value.trim() || "";
      if (!v("name")) { this.toast("Give it a name first"); return; }
      try {
        const r = await this.ws("takeaway_save", { name: v("name"), kind: v("kind"), url: v("url"), place_id: this.s.taEditId });
        this.toast(this.s.taEditId ? `Saved ${r.place.name}` : `🥡 Added ${r.place.name}`);
        this.set({ takeaway: r.places, taEditId: null });
      } catch (e) { this.toast(e.message || String(e)); }
    }

    renderTakeawayPicker(date, meal) {
      const s = this.s;
      if (!s.takeaway) { setTimeout(() => this.loadTakeaway()); return `<h3>🥡 Takeaway</h3><span class="spin"></span>`; }
      const chips = s.takeaway.map((p) => `<button class="chip" data-pick-takeaway="${esc(p.id)}" title="${esc(p.kind)}">${esc(p.icon)} ${esc(p.name)}</button>`).join("");
      const editing = s.taEditId ? s.takeaway.find((p) => p.id === s.taEditId) || {} : {};
      const edit = s.takeawayEdit ? `<div class="box" style="background:var(--card-background-color);margin-top:8px">
          <b>${s.taEditId ? "Change takeaway place" : "Add a favourite"}</b>
          <div class="row" style="margin-top:8px;flex-wrap:wrap"><input name="ta-name" placeholder="Name, e.g. Pho Tau Bay" value="${esc(editing.name || "")}">
            <input name="ta-kind" list="ta-kinds" placeholder="Food, e.g. Vietnamese" value="${esc(editing.kind || "")}"></div>
          <datalist id="ta-kinds">${["Charcoal chicken", "Vietnamese", "Lebanese", "Pizza", "Fish and chips", "Chinese", "Thai", "Indian", "Japanese", "Korean", "Burgers", "Chicken", "Mexican", "Italian", "Kebab", "Sandwiches", "Dessert"].map((k) => `<option value="${k}">`).join("")}</datalist>
          <div class="row" style="margin-top:8px"><input name="ta-url" placeholder="Order link (optional): their website or Uber Eats page" value="${esc(editing.url || "")}"></div>
          <div class="actions"><button class="btn" data-ta-save>${s.taEditId ? "Save" : "Add"}</button>${s.taEditId ? '<button class="btn ghost" data-ta-new>New instead</button>' : ""}<button class="btn ghost" data-ta-done>Done</button></div>
          <div style="margin-top:10px">${s.takeaway.map((p) => `<div class="ta-row"><span>${esc(p.icon)}</span><span class="n">${esc(p.name)} <span class="sub">${p.kind && p.kind.toLowerCase() !== p.name.toLowerCase() ? esc(p.kind) : ""}${p.url ? " 🔗" : ""}</span></span>
            <button data-ta-edit="${esc(p.id)}" title="Change">✏️</button><button data-ta-del="${esc(p.id)}" title="Remove">✕</button></div>`).join("") || '<div class="sub">No takeaway places yet.</div>'}</div></div>` : "";
      return `<h3 style="margin-top:4px">🥡 Takeaway</h3>
        <div class="ta-chips">${chips}<button class="chip" data-ta-edit-open>${s.takeawayEdit ? "Close edit" : "✏️ Edit list"}</button></div>${edit}
        <h3>📖 Or one of our recipes</h3>`;
    }

    renderOrder() {
      const s = this.s;
      const [date, meal] = s.orderFor.split("|");
      const day = (s.plan || []).find((d) => d.date === date);
      const m = day && day.meals[meal];
      if (!m || !m.takeaway) return "";
      const own = safeUrl(m.url);
      return `<div class="box"><h3>${esc(m.icon)} ${esc(m.name)} <span class="sub">· ${meal.toLowerCase()} ${esc(new Date(date + "T12:00").toLocaleDateString(undefined, { weekday: "long" }))}</span></h3>
        <div class="sub">Order it from:</div>
        <div class="actions">${own ? `<a class="btn" href="${esc(own)}" target="_blank" rel="noopener"><ha-icon icon="mdi:open-in-new"></ha-icon>${esc(new URL(own).hostname.replace(/^www\./, ""))}</a>` : ""}
          ${ORDER_APPS.map(([n, f]) => `<a class="btn ${own ? "ghost" : ""}" href="${esc(f(m.name))}" target="_blank" rel="noopener">${n}</a>`).join("")}</div>
        <div class="actions"><button class="btn ghost" data-order-change="${date}|${meal}">Change</button><button class="btn ghost" data-plan-clear="${date}|${meal}">Remove</button><button class="btn ghost" data-order-close>Close</button></div></div>`;
    }

    async planFill() {
      this.set({ planBusy: true });
      const r = await this.ws("plan_fill", { start: this.s.weekStart, days: 7, meal: "Dinner", gluten_free: this.s.gf });
      this.toast(r.filled ? `🎲 Picked ${r.filled}${this.s.gf ? " gluten-free" : ""} dinner${r.filled > 1 ? "s" : ""}` : `No empty dinners to fill (or no ${this.s.gf ? "gluten-free " : ""}dinner recipes saved yet)`);
      this.s.planBusy = false;
      await this.loadPlan();
    }

    budgetDefaults() {
      const b = { ...(this.s.budgetSaved || {}), ...(this.s.budgetDraft || {}) };
      return {
        budget: b.budget || this.s.groceryBudget || "",
        people: this.s.budgetPeople || b.people || 4,
        meals: b.meals || "dinner",
        keep: b.keep !== undefined ? b.keep : true,
        gf: b.gf !== undefined ? b.gf : !!(b.gluten_free || this.s.gf),
        days: this.s.budgetDays || b.days || 7,
        // this week: from today; another week: from its Monday
        from: (this.s.budgetDraft && this.s.budgetDraft.from) || (this.s.weekStart === iso(monday(new Date())) ? iso(new Date()) : this.s.weekStart),
      };
    }

    saveBudgetDraft() {
      // keep what's typed while a −/+ re-renders the form
      const v = (n) => this.shadowRoot.querySelector(`[name="${n}"]`);
      this.s.budgetDraft = { budget: Number(v("bud-amount").value) || "", keep: v("bud-keep").checked, meals: v("bud-meals").value,
        gf: v("bud-gf").checked,
        from: v("bud-from").value || null };
    }

    async planBudget() {
      const root = this.shadowRoot;
      const budget = Number(root.querySelector('[name="bud-amount"]').value);
      const people = Number(this.s.budgetPeople || this.budgetDefaults().people);
      const meals = root.querySelector('[name="bud-meals"]').value;
      const keep = root.querySelector('[name="bud-keep"]').checked;
      const gluten_free = root.querySelector('[name="bud-gf"]').checked;
      const start = root.querySelector('[name="bud-from"]').value || this.s.weekStart;
      const days = Number(this.s.budgetDays || this.budgetDefaults().days);
      if (!(budget > 0)) return this.toast("Type a budget first, like 150");
      this.set({ budgetBusy: true, budgetResult: null, picker: null, orderFor: null });
      try {
        const args = { start, days, budget, people, meals, keep, gluten_free };
        const r = await this.ws("plan_budget", args);
        this.s.budgetLast = args;
        this.s.swapFor = null;
        this.s.budgetForm = false;
        this.s.weekStart = iso(monday(new Date(start + "T12:00")));
        this.s.budgetDraft = null;
        this.s.budgetResult = r;
        this.s.budgetBusy = false;
        await this.loadPlan();
      } catch (e) { this.set({ budgetBusy: false }); this.toast(e.message || String(e)); }
    }

    async budgetAgain() {
      const last = this.s.budgetLast, prev = this.s.budgetResult;
      if (!last) return this.set({ budgetForm: true, budgetResult: null });
      this.set({ budgetBusy: true, swapFor: null });
      try {
        const r = await this.ws("plan_budget", { ...last, avoid: (prev && prev.picked || []).map((p) => p.recipe_id) });
        this.s.budgetResult = r;
        this.s.budgetBusy = false;
        const before = (prev && prev.picked || []).map((p) => p.recipe_id).join();
        if (before === r.picked.map((p) => p.recipe_id).join()) this.toast("Those are the only meals that work. Swap one by hand, or add more recipes.");
        await this.loadPlan();
      } catch (e) { this.set({ budgetBusy: false }); this.toast(e.message || String(e)); }
    }

    async budgetSwap(i, choice) {
      const r = this.s.budgetResult;
      const rows = this.budgetRows(r);
      const row = rows[i];
      if (!row) return;
      try {
        if (choice === "leftovers") {
          await this.ws("plan_set", { date: row.date, meal: row.meal, note: "Leftovers" });
          Object.assign(row, { recipe_id: null, name: "Leftovers", cost: 0, mine: true });
        } else {
          const o = r.options.find((x) => x.recipe_id === choice);
          await this.ws("plan_set", { date: row.date, meal: row.meal, recipe_id: o.recipe_id, servings: r.people });
          Object.assign(row, { recipe_id: o.recipe_id, name: o.name, cost: o.cost, mine: true });
        }
        r.total = Math.round(rows.reduce((a, x) => a + (x.cost || 0), 0) * 100) / 100;
        r.left = Math.round((r.budget - r.total) * 100) / 100;
        r.over = r.total > r.budget + 0.005;
        this.s.swapFor = null;
        await this.loadPlan();
      } catch (e) { this.toast(e.message || String(e)); }
    }

    budgetRows(r) {
      if (!r._rows) r._rows = [...(r.kept || []), ...(r.picked || [])].sort((a, b) => (a.date + a.meal).localeCompare(b.date + b.meal));
      return r._rows;
    }

    renderSwap(r, row) {
      const cats = row.meal === "Breakfast" ? ["Breakfast"] : ["Lunch", "Dinner"];
      const opts = (r.options || []).filter((o) => cats.includes(o.category) && o.recipe_id !== row.recipe_id);
      const inPlan = new Set(this.budgetRows(r).map((x) => x.recipe_id));
      const diff = (c) => { const d = c - (row.cost || 0); return d === 0 ? "same" : `${d > 0 ? "+" : "−"}${money(Math.abs(d))}`; };
      return `<div class="swap">${opts.map((o) => `<div class="pick swap-opt ${r.total + o.cost - (row.cost || 0) > r.budget ? "dear" : ""}" data-swap-pick="${esc(o.recipe_id)}">
          <span>${esc(o.name)}${inPlan.has(o.recipe_id) ? ' <span class="sub">(also on another night)</span>' : ""}</span><span>${money(o.cost)} <span class="sub">${diff(o.cost)}</span></span></div>`).join("")}
        ${row.name !== "Leftovers" ? `<div class="pick swap-opt" data-swap-pick="leftovers"><span>🍱 Leftovers night</span><span>$0.00 <span class="sub">${diff(0)}</span></span></div>` : ""}
        <div class="hint">Red = goes over the budget. Want more choice? Add recipes in Find recipes.</div></div>`;
    }

    renderBudget() {
      const s = this.s;
      if (s.budgetForm) {
        const d = this.budgetDefaults();
        const people = s.budgetPeople || d.people;
        return `<div class="box"><h3>💰 Plan meals to a budget</h3>
          <div class="row bud-row"><label>Budget<div class="money-in"><span>$</span><input name="bud-amount" type="number" inputmode="decimal" min="1" step="1" value="${esc(d.budget)}" placeholder="150"></div></label>
          <label>People<div class="serv"><button data-bud-people="-1">−</button><b>${people}</b><button data-bud-people="1">+</button></div></label></div>
          <div class="row bud-row" style="margin-top:10px"><label>Starting<input type="date" name="bud-from" value="${esc(d.from)}"></label>
          <label>Days<div class="serv"><button data-bud-days="-1">−</button><b>${d.days}</b><button data-bud-days="1">+</button></div></label>
          <span class="sub" style="padding-bottom:6px">${esc(budgetSpan(d.from, d.days))}</span></div>
          <div class="row" style="margin-top:10px"><select name="bud-meals">${[["dinner", "Dinners"], ["lunch_dinner", "Lunches and dinners"], ["all", "Breakfast, lunch and dinner"]].map(([v, l]) => `<option value="${v}" ${v === d.meals ? "selected" : ""}>${l}</option>`).join("")}</select></div>
          <label class="toggle"><input type="checkbox" name="bud-keep" ${d.keep ? "checked" : ""}> Keep meals already planned (their cost counts)</label>
          <label class="toggle"><input type="checkbox" name="bud-gf" ${d.gf ? "checked" : ""}> 🌾 Gluten-free meals only (${s.recipes.filter((r) => r.gluten_free).length} recipes)</label>
          <div class="hint">Plans ${d.days} day${d.days === 1 ? "" : "s"}. Picks from your saved recipes, sized for ${people} ${people === 1 ? "person" : "people"}, priced at the cheapest store. Takeaway nights and notes stay as they are.${s.groceryBudget && !s.budgetSaved ? ` Started from your weekly grocery budget.` : ""}</div>
          <div class="actions"><button class="btn" data-bud-go ${s.budgetBusy ? "disabled" : ""}>${s.budgetBusy ? '<span class="spin"></span> Pricing recipes…' : "Plan meals"}</button>
          <button class="btn ghost" data-bud-cancel ${s.budgetBusy ? "disabled" : ""}>Cancel</button></div>
          ${s.budgetBusy ? '<div class="hint">Checking prices can take a minute the first time. After that it\'s quick.</div>' : ""}</div>`;
      }
      const r = s.budgetResult;
      if (!r || !inWeek(r.start, s.weekStart)) return "";
      const day = (x) => new Date(x.date + "T12:00").toLocaleDateString(undefined, { weekday: "short" });
      const rows = this.budgetRows(r);
      const pct = Math.min(100, Math.round((r.total / r.budget) * 100));
      const notes = [];
      if (r.gluten_free) notes.push(`🌾 gluten-free recipes only${r.kept && r.kept.length ? " (meals you kept are left as they are)" : ""}`);
      if (r.skipped) notes.push(`${r.skipped} takeaway or note ${r.skipped === 1 ? "night" : "nights"} left out`);
      if (r.unpriced) notes.push(`${r.unpriced} ingredient${r.unpriced === 1 ? "" : "s"} couldn't be priced`);
      if (r.open > r.picked.length) notes.push(`${r.open - r.picked.length} meal${r.open - r.picked.length === 1 ? "" : "s"} left empty (not enough recipes for that meal)`);
      return `<div class="box"><h3>${r.over ? "⚠️" : "✅"} ${rows.length} meal${rows.length === 1 ? "" : "s"} for ${r.people}${r.days ? `, ${esc(budgetSpan(r.start, r.days))}` : ""}: ${money(r.total)} of ${money(r.budget)}</h3>
        <div class="bud-bar ${r.over ? "over" : ""}"><span style="width:${pct}%"></span></div>
        <div class="sub" style="margin:6px 0 8px">${r.over ? `${money(-r.left)} over. With ${r.recipe_count || "your"} recipe${r.recipe_count === 1 ? "" : "s"} for these meals, the cheapest ones for ${r.people} still cost more than ${money(r.budget)}. Swap a night for Leftovers, raise the budget, or add cheaper recipes in Find recipes.` : `${money(r.left)} to spare`}</div>
        ${rows.map((x, i) => `<div class="cost-row"><span>${day(x)} ${x.meal === "Dinner" ? "" : `${x.meal.toLowerCase()} `}· ${esc(x.name)}${x.kept ? ' <span class="sub">(kept)</span>' : x.mine ? ' <span class="sub">(your pick)</span>' : ""}</span><span>${x.cost == null ? "?" : money(x.cost)}</span>
          <button class="swap-btn" data-swap="${i}">${s.swapFor === i ? "Close" : "Swap"}</button></div>${s.swapFor === i ? this.renderSwap(r, x) : ""}`).join("")}
        <div class="hint">${notes.length ? notes.join(" · ") + ". " : ""}Costs are whole packs at the cheapest store, so things shared between recipes (oil, garlic…) are counted twice and the real shop usually comes in a bit under.</div>
        <div class="actions"><button class="btn" data-week-list><ha-icon icon="mdi:cart-plus"></ha-icon>Shopping for the week</button>
          <button class="btn ghost" data-bud-again ${s.budgetBusy ? "disabled" : ""}>${s.budgetBusy ? '<span class="spin"></span> Picking…' : "🎲 Try different meals"}</button><button class="btn ghost" data-bud-edit>Change budget</button><button class="btn ghost" data-bud-close>Close</button></div></div>`;
    }

    async weekToList() {
      const r = await this.ws("plan_shopping", { start: this.s.weekStart, days: 7 });
      this.set({ weekList: r.items });
    }

    async addWeek() {
      const items = this.s.weekList.filter((x) => x.include).map((x) => x.item);
      if (!items.length) return this.toast("Nothing ticked");
      this.set({ planBusy: true });
      try {
        const res = await this.ws("add_to_list", { items, recipe_name: "Meal plan" });
        this.toast(`🛒 Added ${res.added} to the shopping list${res.merged ? `, ${res.merged} already on it` : ""}`);
        this.s.weekList = null;
      } catch (e) { this.toast(e.message || String(e)); }
      this.set({ planBusy: false });
    }

    async addToPlan() {
      const root = this.shadowRoot;
      const date = root.querySelector('[name="plan-date"]').value;
      const meal = root.querySelector('[name="plan-meal"]').value;
      if (!date) return this.toast("Pick a day");
      await this.ws("plan_set", { date, meal, recipe_id: this.s.recipe.id });
      this.toast(`📅 Planned for ${meal.toLowerCase()} on ${new Date(date + "T12:00").toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "short" })}`);
      this.set({ planForm: false, plan: null });
    }

    // ---------- cost, cooking log, surprise
    async workOutCost() {
      this.set({ costing: true, cost: null });
      try {
        const cost = await this.ws("cost", { recipe: this.s.recipe, servings: this.s.servings || null });
        this.set({ costing: false, cost });
      } catch (e) { this.set({ costing: false }); this.toast(e.message || String(e)); }
    }

    async saveCooked() {
      const root = this.shadowRoot;
      const rating = Number(root.querySelector("[data-cooked-rating]")?.dataset.value || 0) || null;
      const note = root.querySelector('[name="cooked-note"]')?.value || "";
      const r = await this.ws("cooked", { recipe_id: this.s.recipe.id, rating, note });
      this.toast("👩‍🍳 Nice! Logged it");
      this.set({ recipe: r, cookedForm: false });
      this.load();
    }

    async rate(n) {
      const r = await this.ws("rate", { recipe_id: this.s.recipe.id, rating: n === this.s.recipe.rating ? 0 : n });
      this.set({ recipe: r });
      this.load();
    }

    async surpriseMe() {
      try {
        const cat = this.s.cat === "" ? null : this.s.cat;
        const r = await this.ws("surprise", { category: cat, gluten_free: this.s.gf });
        this.toast(`🎲 How about ${r.name}?`);
        await this.show(r, false);
      } catch (e) { this.toast(e.message || String(e)); }
    }

    async fillFromBought() {
      try {
        const r = await this.ws("recently_bought", { days: 14 });
        if (!r.items.length) return this.toast("Nothing bought in the last 2 weeks yet. Tick items off the list or scan receipts.");
        const have = new Set(this.haveList().map((x) => x.toLowerCase()));
        const add = r.items.filter((x) => !have.has(x.toLowerCase()));
        this.set({ haveText: [...this.haveList(), ...add].join(", ") });
        this.toast(`Added ${add.length} things you bought in the last 2 weeks`);
      } catch (e) { this.toast(e.message || String(e)); }
    }

    // ---------- photos
    shrink(file, max) {
      return new Promise((resolve, reject) => {
        const url = URL.createObjectURL(file);
        const img = new Image();
        img.onload = () => {
          const scale = Math.min(1, max / Math.max(img.width, img.height));
          const c = document.createElement("canvas");
          c.width = Math.round(img.width * scale); c.height = Math.round(img.height * scale);
          c.getContext("2d").drawImage(img, 0, 0, c.width, c.height);
          URL.revokeObjectURL(url);
          resolve(c.toDataURL("image/jpeg", 0.85));
        };
        img.onerror = () => { URL.revokeObjectURL(url); reject(new Error("Couldn't open that picture")); };
        img.src = url;
      });
    }

    // Photo of the dish, for the editor: fills in the photo field without losing what's typed.
    async dishPhotoForDraft(file) {
      if (!file) return;
      const root = this.shadowRoot;
      const box = root.querySelector("[data-photo-preview]");
      if (box) box.classList.add("busy");
      try {
        const { url } = await this.ws("photo", { image: await this.shrink(file, 1600) });
        if (this.s.view !== "edit") return;
        this.readDraft();
        this.s.draft.image = url;
        this.toast("📷 Photo added. Save the recipe to keep it");
      } catch (e) {
        if (this.s.view === "edit") this.readDraft();
        this.toast(e.message || String(e));
      }
      root.querySelector("[data-photo-preview]")?.classList.remove("busy");
    }

    // Photo of the dish straight from a saved recipe's page.
    async dishPhotoForRecipe(file) {
      const r = this.s.recipe;
      if (!file || !r || !r.id) return;
      this.set({ photoBusy: true });
      try {
        const { url } = await this.ws("photo", { image: await this.shrink(file, 1600) });
        const saved = await this.ws("save", { recipe: { ...r, image: url } });
        this.s.photoBusy = false;
        await this.load();
        await this.show(saved, false);
        this.toast("📷 Photo saved");
      } catch (e) { this.set({ photoBusy: false }); this.toast(e.message || String(e)); }
    }

    // ---------- pasted text
    async readPasted() {
      const text = this.shadowRoot.querySelector("[data-paste-text]")?.value || "";
      if (!text.trim()) return this.toast("Paste a recipe in the box first");
      try {
        const recipe = await this.ws("parse_text", { text });
        this.s.error = "";
        this.edit(recipe);
        this.toast(`📋 Found ${recipe.ingredients.length} ingredients and ${recipe.steps.length} steps. Check it over, then Save`);
      } catch (e) { this.toast(e.message || String(e)); }
    }

    // ---------- scan a photo
    async scanPhoto(file) {
      if (!file) return;
      this.set({ scanning: true, error: "" });
      try {
        const image = await this.shrink(file, 2000);
        const recipe = await this.ws("scan", { image });
        this.s.scanning = false;
        this.edit(recipe);
        this.toast("📷 Read it! Check it over, then Save");
      } catch (e) { this.set({ scanning: false, error: e.message || String(e) }); }
    }

    // ------------------------------------------------------------ rendering

    render() {
      if (!this.shadowRoot) return;
      const s = this.s;
      const c = this.config || {};
      const tabs = [["list", "My recipes"], ["plan", "Plan"], ["make", "What can I make?"], ["online", "Find recipes"], ["edit", "Add"]];
      const active = s.view === "detail" ? (s.fromPlan ? "plan" : s.have ? "make" : s.online ? "online" : "list") : s.view;
      let body = "";
      if (s.view === "list") body = this.renderList();
      else if (s.view === "online") body = this.renderOnline();
      else if (s.view === "make") body = this.renderMake();
      else if (s.view === "plan") body = this.renderPlan();
      else if (s.view === "detail") body = this.renderDetail();
      else if (s.view === "edit") body = this.renderEdit();
      const keep = this.shadowRoot.activeElement;
      const keepName = keep?.getAttribute?.("data-keep");
      const caret = keep?.selectionStart;
      this.shadowRoot.innerHTML = `
        <style>${CSS} :host { --gs-accent: ${esc(c.accent)}; }</style>
        <ha-card>
          <div class="wrap">
            <div class="top">
              <div class="title"><ha-icon icon="mdi:chef-hat"></ha-icon>${esc(c.title)}</div>
              <div class="tabs">${tabs.map(([v, l]) => `<button class="tab ${active === v ? "on" : ""}" data-tab="${v}">${l}</button>`).join("")}</div>
            </div>
            ${s.error && !["edit", "online", "make", "plan"].includes(s.view) ? `<div class="err">${esc(s.error)}</div>` : ""}
            ${body}
            ${s.toast ? `<div class="toast">${esc(s.toast)}</div>` : ""}
          </div>
          ${s.cook && s.recipe ? this.renderCook() : ""}
        </ha-card>`;
      this.bind();
      if (keepName) {
        const el = this.shadowRoot.querySelector(`[data-keep="${keepName}"]`);
        if (el) { el.focus(); try { el.setSelectionRange(caret, caret); } catch (e) { /* not a text box */ } }
      }
    }

    tile(r, online) {
      const meta = [r.gluten_free ? "🌾 GF" : "", r.rating ? "★".repeat(r.rating) : "", mins((r.prep_minutes || 0) + (r.cook_minutes || 0)), r.family ? (r.author ? `From ${r.author}` : "Family") : r.source_name]
        .filter(Boolean).join(" · ");
      return `<div class="tile" data-${online ? "online" : "open"}="${esc(online ? r.online_id : r.id)}">
        <div class="pic" style="${safeUrl(r.image) ? `background-image:url('${esc(safeUrl(r.image))}')` : ""}">${safeUrl(r.image) ? "" : '<ha-icon icon="mdi:silverware-fork-knife"></ha-icon>'}</div>
        ${r.family ? '<div class="badge"><ha-icon icon="mdi:heart"></ha-icon>Family</div>' : ""}
        ${online && r.saved ? '<div class="badge"><ha-icon icon="mdi:check"></ha-icon>Saved</div>' : ""}
        ${r.favourite ? '<ha-icon class="fav" icon="mdi:star"></ha-icon>' : ""}
        <div class="body"><div class="name">${esc(r.name)}</div>${meta ? `<div class="meta">${esc(meta)}</div>` : ""}</div>
      </div>`;
    }

    renderList() {
      const s = this.s;
      if (!s.loaded) return `<div class="empty"><span class="spin"></span></div>`;
      const f = s.filter.toLowerCase();
      const list = s.recipes.filter((r) =>
        (!f || r.name.toLowerCase().includes(f) || (r.tags || []).some((t) => t.toLowerCase().includes(f)) || (r.author || "").toLowerCase().includes(f))
        && (!s.cat || r.category === s.cat) && (!s.onlyFamily || r.family) && (!s.gf || r.gluten_free));
      if (!s.recipes.length) {
        return `<div class="empty"><ha-icon icon="mdi:book-open-page-variant-outline"></ha-icon>
          No recipes yet.<br>Add a family recipe, or find one online.
          <div class="actions" style="justify-content:center"><button class="btn" data-tab="edit"><ha-icon icon="mdi:plus"></ha-icon>Add a family recipe</button>
          <button class="btn ghost" data-tab="online"><ha-icon icon="mdi:magnify"></ha-icon>Find recipes</button></div></div>`;
      }
      const count = (c) => s.recipes.filter((r) => r.category === c).length;
      const groups = CATS.map(([c]) => [c, list.filter((r) => r.category === c)]).filter(([, rs]) => rs.length);
      return `
        <div class="row"><input data-keep="filter" data-input="filter" placeholder="Search my recipes, tags or who it's from" value="${esc(s.filter)}">
          <button class="btn ghost" data-surprise style="flex:0">🎲 Surprise me</button></div>
        <div class="chips">
          <button class="chip ${!s.cat ? "on" : ""}" data-cat="">All ${s.recipes.length}</button>
          ${CATS.filter(([c]) => count(c)).map(([c, i]) => `<button class="chip ${s.cat === c ? "on" : ""}" data-cat="${c}">${i} ${c} ${count(c)}</button>`).join("")}
          <button class="chip ${s.onlyFamily ? "on" : ""}" data-family>❤️ Family</button>
          <button class="chip gf ${s.gf ? "on" : ""}" data-gf>🌾 Gluten-free ${s.recipes.filter((r) => r.gluten_free).length}</button>
        </div>
        ${s.gf ? `<div class="actions"><button class="btn ghost" data-gf-starters ${s.gfAdding ? "disabled" : ""}>${s.gfAdding ? '<span class="spin"></span> Adding recipes…' : "🌾 Add gluten-free dinners from RecipeTin Eats"}</button></div>` : ""}
        ${groups.length ? groups.map(([c, rs]) => `<h3 class="cat">${catIcon(c)} ${c} <span class="sub">${rs.length}</span></h3>
          <div class="grid">${rs.map((r) => this.tile(r, false)).join("")}</div>`).join("") : `<div class="empty">Nothing matches.${s.gf ? " Gluten-free only is on: tap 🌾 to show everything, or open a recipe and mark it gluten-free." : ""}</div>`}`;
    }

    renderOnline() {
      const s = this.s;
      const google = s.query.trim() ? `https://www.google.com/search?q=${encodeURIComponent((s.gf ? "gluten free " : "") + s.query.trim() + " recipe")}` : "";
      return `
        <div class="box">
          <h3><ha-icon icon="mdi:magnify"></ha-icon>Search recipes</h3>
          <div class="row"><input data-keep="query" data-input="query" placeholder="e.g. lasagne, chicken, beef curry" value="${esc(s.query)}">
          <button class="btn" data-search style="flex:0">${s.searching ? '<span class="spin"></span>' : "Search"}</button></div>
          ${google ? `<div class="hint">Want more? <a href="${esc(google)}" target="_blank" rel="noreferrer">Search Google for "${s.gf ? "gluten free " : ""}${esc(s.query.trim())} recipe"</a>, then paste the link below.</div>` : ""}
        </div>
        <div class="box">
          <h3><ha-icon icon="mdi:link-variant"></ha-icon>Save a recipe from any website</h3>
          <div class="row"><input data-keep="url" data-input="importUrl" placeholder="Paste a recipe link (RecipeTin Eats, taste.com.au, BBC Good Food…)" value="${esc(s.importUrl)}">
          <button class="btn" data-import style="flex:0">${s.importing ? '<span class="spin"></span>' : "Get recipe"}</button></div>
        </div>
        ${s.error ? `<div class="err">${esc(s.error)}</div>` : ""}
        ${s.busy ? `<div class="empty"><span class="spin"></span></div>` : ""}
        ${s.results.length ? `<div class="grid">${s.results.map((r) => this.tile(r, true)).join("")}</div>`
          : s.query && !s.searching && s.searchedFor === s.query ? `<div class="empty">No recipes found. Try one main ingredient, or search Google.</div>` : ""}`;
    }

    renderDetail() {
      const s = this.s;
      const r = s.recipe;
      if (!r) return "";
      const total = (r.prep_minutes || 0) + (r.cook_minutes || 0);
      const scaledFrom = r.servings && s.servings && s.servings !== r.servings;
      let n = 0;
      const steps = (r.steps || []).map((st, i) => {
        if (/:$/.test(st) && st.length < 60) return `<div class="step head">${esc(st)}</div>`;
        n += 1;
        return `<div class="step ${s.done[i] ? "done" : ""}" data-step="${i}"><div class="n">${n}</div><div>${esc(st)}</div></div>`;
      }).join("");
      const ticked = s.rows.filter((x) => x.include).length;
      const img = safeUrl(r.image);
      return `
        <div class="back" data-back><ha-icon icon="mdi:arrow-left"></ha-icon>Back</div>
        ${img ? `<div class="hero" style="background-image:url('${esc(img)}')"></div>` : ""}
        <h2>${esc(r.name)} ${r.favourite ? "⭐" : ""}</h2>
        <div class="sub">${r.family ? `❤️ Family recipe${r.author ? ` from ${esc(r.author)}` : ""}` : ""}
          ${!r.family && r.source ? `From <a href="${esc(safeUrl(r.source))}" target="_blank" rel="noreferrer">${esc(r.source_name || "the web")}</a>` : ""}
          ${r.family && r.source ? ` · <a href="${esc(safeUrl(r.source))}" target="_blank" rel="noreferrer">original</a>` : ""}</div>
        ${r.description ? `<p>${esc(r.description)}</p>` : ""}
        <div class="facts">
          ${r.category ? `<span>${catIcon(r.category)} ${esc(r.category)}</span>` : ""}
          ${r.gluten_free ? `<span>🌾 Gluten-free</span>` : ""}
          ${r.prep_minutes ? `<span><ha-icon icon="mdi:knife"></ha-icon>Prep ${mins(r.prep_minutes)}</span>` : ""}
          ${r.cook_minutes ? `<span><ha-icon icon="mdi:stove"></ha-icon>Cook ${mins(r.cook_minutes)}</span>` : ""}
          ${total && r.prep_minutes && r.cook_minutes ? `<span><ha-icon icon="mdi:clock-outline"></ha-icon>${mins(total)}</span>` : ""}
          ${(r.tags || []).length ? `<span><ha-icon icon="mdi:tag-outline"></ha-icon>${esc(r.tags.join(", "))}</span>` : ""}
          ${r.cooked_count ? `<span>👩‍🍳 Cooked ${r.cooked_count}× · last ${esc(r.last_cooked || "")}</span>` : ""}
        </div>
        ${!s.online ? `<div class="stars">${stars(r.rating, "data-rate")}</div>` : ""}
        <div class="actions">
          ${s.online ? `<button class="btn" data-save-online><ha-icon icon="mdi:content-save"></ha-icon>Save to my recipes</button>
            <button class="btn ghost" data-save-family><ha-icon icon="mdi:heart"></ha-icon>Save as family recipe</button>`
          : `<button class="btn ghost" data-edit><ha-icon icon="mdi:pencil"></ha-icon>Edit</button>
            <button class="btn ghost" data-fav><ha-icon icon="mdi:${r.favourite ? "star" : "star-outline"}"></ha-icon>${r.favourite ? "Favourite" : "Favourite"}</button>
            <button class="btn" data-cook><ha-icon icon="mdi:chef-hat"></ha-icon>Start cooking</button>
            <button class="btn ghost" data-cooked-open><ha-icon icon="mdi:check-circle-outline"></ha-icon>I cooked this</button>
            <button class="btn ghost" data-plan-open><ha-icon icon="mdi:calendar-plus"></ha-icon>Add to plan</button>
            <label class="btn ghost">${s.photoBusy ? '<span class="spin"></span> Saving…' : `<ha-icon icon="mdi:camera"></ha-icon>${img ? "New photo" : "Add photo"}`}
              <input type="file" accept="image/*" data-dish-photo style="display:none"></label>
            <button class="btn ghost" data-delete><ha-icon icon="mdi:delete-outline"></ha-icon>Delete</button>`}
          ${s.online ? `<button class="btn ghost" data-cook><ha-icon icon="mdi:chef-hat"></ha-icon>Start cooking</button>` : ""}
        </div>
        ${this.renderGluten(r)}
        ${s.cookedForm ? `<div class="box"><h3>👩‍🍳 How was it?</h3>
          <div class="stars big" data-cooked-rating data-value="${r.rating || 0}">${stars(r.rating, "data-cr")}</div>
          <input name="cooked-note" placeholder="Notes for next time (optional): kids loved it, less chilli…">
          <div class="actions"><button class="btn" data-cooked-save>Save</button><button class="btn ghost" data-cooked-cancel>Cancel</button></div></div>` : ""}
        ${s.planForm ? `<div class="box"><h3>📅 Add to the meal plan</h3>
          <div class="row"><input type="date" name="plan-date" value="${iso(new Date())}">
          <select name="plan-meal">${MEALS.map(([m]) => `<option ${m === (["Breakfast", "Lunch"].includes(r.category) ? r.category : "Dinner") ? "selected" : ""}>${m}</option>`).join("")}</select></div>
          <div class="actions"><button class="btn" data-plan-save>Add</button><button class="btn ghost" data-plan-cancel>Cancel</button></div></div>` : ""}
        <div class="cols">
          <div>
            <h3><ha-icon icon="mdi:format-list-checks"></ha-icon>Ingredients
              <span style="flex:1"></span>
              <span class="serv"><button data-serv="-1">−</button><span>${s.servings ? `${s.servings} serves` : "serves ?"}</span><button data-serv="1">+</button></span>
            </h3>
            ${scaledFrom ? `<div class="hint">Scaled from ${r.servings} serves</div>` : ""}
            ${s.rows.map((x, i) => `<div class="ing ${x.include ? "" : "off"}" data-ing="${i}">
              <input type="checkbox" ${x.include ? "checked" : ""} tabindex="-1">
              <div><div class="line">${esc(x.line)}</div>${x.have ? `<div class="item">✓ You have this</div>` : x.item.toLowerCase() !== x.line.toLowerCase() ? `<div class="item">🛒 ${esc(x.item)}</div>` : ""}</div></div>`).join("")}
            <div class="actions"><button class="btn" data-add ${s.busy ? "disabled" : ""}><ha-icon icon="mdi:cart-plus"></ha-icon>Add ${ticked} to shopping list</button></div>
            <div class="hint">Untick what you already have. Grocery Saver prices whatever you add.</div>
            ${this.renderCost()}
          </div>
          <div>
            <h3><ha-icon icon="mdi:chef-hat"></ha-icon>Method</h3>
            ${steps || '<div class="sub">No steps written down yet.</div>'}
            ${r.notes ? `<h3><ha-icon icon="mdi:note-text-outline"></ha-icon>Notes</h3><div class="notes">${esc(r.notes)}</div>` : ""}
            ${(r.cook_log || []).length ? `<h3><ha-icon icon="mdi:history"></ha-icon>Cooking notes</h3>${r.cook_log.map((l) =>
              `<div class="log"><span class="sub">${esc(l.date)}${l.rating ? ` · ${"★".repeat(l.rating)}` : ""}</span><div>${esc(l.note)}</div></div>`).join("")}` : ""}
          </div>
        </div>`;
    }

    renderCost() {
      const s = this.s;
      const r = s.recipe;
      const c = s.cost;
      const saved = r.cost;
      if (s.costing) return `<div class="box"><span class="spin"></span> Checking prices at the stores…</div>`;
      if (c) {
        const stores = Object.entries(c.stores || {}).filter(([, v]) => v.priced).map(([k, v]) =>
          `${k[0].toUpperCase() + k.slice(1)} ${money(v.total)} (${v.priced}/${c.count})`).join(" · ");
        return `<div class="box"><h3>💰 About ${money(c.total)}${c.per_serve ? ` · ${money(c.per_serve)} a serve` : ""}</h3>
          ${c.items.map((i) => `<div class="cost-row"><span>${esc(i.item)}</span><span class="sub">${esc(i.store)}</span><b>${money(i.price)}</b></div>`).join("")}
          ${c.unpriced.length ? `<div class="hint">Couldn't price: ${esc(c.unpriced.join(", "))}</div>` : ""}
          <div class="hint">Cheapest store for each item, whole packs (you'll have leftovers of some).${stores ? ` By store: ${esc(stores)}.` : ""}</div></div>`;
      }
      return `<div class="actions"><button class="btn ghost" data-cost><ha-icon icon="mdi:currency-usd"></ha-icon>${saved ? `About ${money(saved.total)}${saved.per_serve ? ` (${money(saved.per_serve)}/serve)` : ""} · recheck` : "Work out the cost"}</button></div>`;
    }

    renderPlan() {
      const s = this.s;
      if (!s.plan) { setTimeout(() => this.loadPlan()); return `<div class="empty"><span class="spin"></span></div>`; }
      const start = new Date(s.weekStart + "T12:00");
      const today = iso(new Date());
      const label = `${start.toLocaleDateString(undefined, { day: "numeric", month: "short" })} – ${addDays(start, 6).toLocaleDateString(undefined, { day: "numeric", month: "short" })}`;
      const slot = (d, meal, icon) => {
        const m = d.meals[meal];
        if (m && m.recipe_id) return `<div class="slot filled" data-plan-open-recipe="${esc(m.recipe_id)}" data-plan-servings="${m.servings || ""}">
          <div class="thumb" style="${safeUrl(m.image) ? `background-image:url('${esc(safeUrl(m.image))}')` : ""}">${safeUrl(m.image) ? "" : icon}</div>
          <div class="sname">${esc(m.name)}${m.cost != null ? `<div class="sc">${money(m.cost)}</div>` : ""}</div><button class="x" data-plan-clear="${d.date}|${meal}">✕</button></div>`;
        if (m && m.takeaway) return `<div class="slot filled takeaway" data-plan-order="${d.date}|${meal}">
          <div class="thumb">${esc(m.icon || "🥡")}</div><div class="sname"><div class="tag">Takeaway</div>${esc(m.name)}</div><button class="x" data-plan-clear="${d.date}|${meal}">✕</button></div>`;
        if (m && m.note) return `<div class="slot filled"><div class="thumb">${icon}</div><div class="sname">${esc(m.note)}</div><button class="x" data-plan-clear="${d.date}|${meal}">✕</button></div>`;
        return `<div class="slot empty" data-plan-pick="${d.date}|${meal}"><span class="sub">${icon} + ${meal}</span></div>`;
      };
      const picker = s.picker ? (() => {
        const [date, meal] = s.picker.split("|");
        const f = s.pickFilter.toLowerCase();
        const want = meal === "Breakfast" ? ["Breakfast", "Baking"] : meal === "Lunch" ? ["Lunch", "Dinner", "Sides", "Snacks"] : ["Dinner", "Lunch", "Sides"];
        const list = s.recipes.filter((r) => (!f || r.name.toLowerCase().includes(f)) && (!s.gf || r.gluten_free))
          .sort((a, b) => (want.includes(b.category) - want.includes(a.category)) || a.name.localeCompare(b.name));
        return `<div class="box"><h3>${meal} on ${new Date(date + "T12:00").toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "short" })}</h3>
          ${this.renderTakeawayPicker(date, meal)}
          <div class="row"><input data-keep="pick" data-input="pickFilter" placeholder="Search my recipes" value="${esc(s.pickFilter)}">
          <button class="btn ghost" data-pick-surprise style="flex:0">🎲</button><button class="btn ghost" data-pick-cancel style="flex:0">Cancel</button></div>
          <div class="pick-list">${list.map((r) => `<div class="pick" data-pick-recipe="${esc(r.id)}">${catIcon(r.category)} ${esc(r.name)}${r.gluten_free ? " 🌾" : ""}${r.rating ? ` <span class="sub">${"★".repeat(r.rating)}</span>` : ""}</div>`).join("") || `<div class="sub">${s.gf ? "No gluten-free recipes yet." : "No saved recipes yet."}</div>`}</div>
          <div class="row" style="margin-top:8px"><input name="pick-note" placeholder="Or just a note: Leftovers, Out, At Nan's…"><button class="btn ghost" data-pick-note style="flex:0">Add note</button></div></div>`;
      })() : "";
      const planned = s.plan.flatMap((d) => Object.values(d.meals)).filter((m) => m.recipe_id);
      const costed = planned.filter((m) => m.cost != null);
      const weekTotal = costed.reduce((a, m) => a + m.cost, 0);
      const target = s.budgetSaved && s.budgetSaved.start === s.weekStart && (s.budgetSaved.days || 7) === 7 ? s.budgetSaved.budget : 0;
      const weekCost = costed.length && !s.budgetForm && !(s.budgetResult && inWeek(s.budgetResult.start, s.weekStart))
        ? `<div class="week-cost ${target && weekTotal > target ? "over" : ""}">💰 Planned meals ≈ <b>${money(weekTotal)}</b>${target ? ` of ${money(target)} budget` : ""}${costed.length < planned.length ? ` <span class="sub">(${planned.length - costed.length} not priced yet)</span>` : ""}</div>` : "";
      const week = s.weekList ? `<div class="box"><h3>🛒 This week's shopping</h3>
          ${s.weekList.map((x, i) => `<div class="ing ${x.include ? "" : "off"}" data-week-ing="${i}"><input type="checkbox" ${x.include ? "checked" : ""} tabindex="-1">
            <div><div class="line">${esc(x.item)}</div><div class="item">${esc(x.recipe)} · ${esc(new Date(x.date + "T12:00").toLocaleDateString(undefined, { weekday: "short" }))}</div></div></div>`).join("") || '<div class="sub">Nothing planned this week.</div>'}
          <div class="actions"><button class="btn" data-week-add ${s.planBusy ? "disabled" : ""}><ha-icon icon="mdi:cart-plus"></ha-icon>Add ${s.weekList.filter((x) => x.include).length} to shopping list</button>
          <button class="btn ghost" data-week-cancel>Close</button></div>
          <div class="hint">The same item from different recipes is merged on the list.</div></div>` : "";
      return `
        <div class="row plan-nav"><button class="btn ghost" data-week="-7" style="flex:0">‹</button>
          <div style="text-align:center"><b>${label}</b>${s.weekStart !== iso(monday(new Date())) ? ` · <a href="#" data-week="0">This week</a>` : ""}</div>
          <button class="btn ghost" data-week="7" style="flex:0">›</button></div>
        <div class="actions"><button class="btn ghost" data-plan-fill ${s.planBusy ? "disabled" : ""}>🎲 Fill empty dinners</button>
          <button class="btn ghost" data-bud-open ${s.budgetBusy ? "disabled" : ""}>💰 Plan to a budget</button>
          <button class="btn" data-week-list><ha-icon icon="mdi:cart-plus"></ha-icon>Shopping for the week</button></div>
        <div class="chips">${this.gfChip()}</div>
        ${weekCost}${this.renderBudget()}${picker}${s.orderFor && !s.picker ? this.renderOrder() : ""}${week}
        <div class="week">${s.plan.map((d) => `<div class="day ${d.date === today ? "today" : ""}">
          <div class="dname">${new Date(d.date + "T12:00").toLocaleDateString(undefined, { weekday: "short", day: "numeric" })}${d.date === today ? " · today" : ""}</div>
          ${MEALS.map(([m, i]) => slot(d, m, i)).join("")}</div>`).join("")}</div>`;
    }

    renderCook() {
      const s = this.s;
      const steps = this.cookSteps();
      const i = s.cook.i;
      const step = steps[i] || "No method written down for this recipe.";
      const timers = timersIn(step);
      return `<div class="cook">
        <div class="cook-top"><b>${esc(s.recipe.name)}</b><span class="sub">Step ${Math.min(i + 1, steps.length)} of ${steps.length}</span>
          <span style="flex:1"></span>
          <button class="btn ghost" data-cook-ing>${s.cook.showIng ? "Hide" : "Show"} ingredients</button>
          <button class="btn ghost" data-cook-close>✕ Done</button></div>
        ${s.timers.length ? `<div class="cook-timers">${s.timers.map((t) => `<div class="ctimer ${t.done ? "ring" : ""}">⏱ ${esc(t.label)} <b data-timer-left="${t.id}">${t.done ? "Done!" : clock((t.end - Date.now()) / 1000)}</b> <button data-timer-stop="${t.id}">✕</button></div>`).join("")}</div>` : ""}
        <div class="cook-body">
          ${s.cook.showIng ? `<div class="cook-ing">${s.rows.map((x) => `<div>${esc(x.line)}</div>`).join("")}</div>` : ""}
          <div class="cook-step">${esc(step)}</div>
        </div>
        ${timers.length ? `<div class="actions" style="justify-content:center">${timers.map((t) => `<button class="btn" data-timer-start="${t.secs}" data-timer-label="${esc(t.label)}">⏱ Start ${esc(t.label)} timer</button>`).join("")}</div>` : ""}
        <div class="cook-nav"><button class="btn ghost big" data-cook-go="-1" ${i === 0 ? "disabled" : ""}>‹ Back</button>
          <button class="btn big" data-cook-go="1" ${i >= steps.length - 1 ? "disabled" : ""}>Next ›</button></div>
      </div>`;
    }

    renderEdit() {
      const s = this.s;
      const d = s.draft || {};
      return `
        ${d.id ? `<div class="back" data-cancel-edit><ha-icon icon="mdi:arrow-left"></ha-icon>Cancel</div>` : ""}
        <h2>${d.id ? `Edit ${esc(d.name)}` : "Add a recipe"}</h2>
        ${!d.id && !d.name ? `<div class="box"><h3><ha-icon icon="mdi:camera"></ha-icon>Scan a recipe card or cookbook page</h3>
          <div class="hint" style="margin-top:0">Take a photo and AI types it in for you to check.</div>
          <div class="actions"><label class="btn" style="margin:0">${s.scanning ? '<span class="spin"></span> Reading…' : '<ha-icon icon="mdi:camera"></ha-icon>Take or choose a photo'}
            <input type="file" accept="image/*" data-scan style="display:none"></label></div></div>
          <div class="box"><h3><ha-icon icon="mdi:content-paste"></ha-icon>Paste a recipe</h3>
          <div class="hint" style="margin-top:0">Copy a recipe from Google's AI answer, a message or an email, paste it here, and it's split into ingredients and method for you to check.</div>
          <textarea data-paste-text placeholder="Paste the whole recipe here…" style="min-height:90px"></textarea>
          <div class="actions"><button class="btn" data-paste-read><ha-icon icon="mdi:text-recognition"></ha-icon>Read it</button></div></div>
          <div class="hint">Or type it in below. To copy one from a website, use <a href="#" data-tab="online">Find recipes</a> and paste the link.</div>` : ""}
        <label>Name</label><input name="name" value="${esc(d.name)}" placeholder="Nana's apple crumble">
        <div class="row">
          <div><label>Who it's from</label><input name="author" value="${esc(d.author)}" placeholder="Nana"></div>
          <div><label>Serves</label><input name="servings" type="number" min="1" value="${esc(d.servings ?? "")}"></div>
        </div>
        <label>Category</label>
        <select name="category">${CATS.map(([c, i]) => `<option value="${c}" ${(d.category || "Dinner") === c ? "selected" : ""}>${i} ${c}</option>`).join("")}</select>
        <div class="row">
          <div><label>Prep (minutes)</label><input name="prep" type="number" min="0" value="${esc(d.prep_minutes ?? "")}"></div>
          <div><label>Cook (minutes)</label><input name="cook" type="number" min="0" value="${esc(d.cook_minutes ?? "")}"></div>
        </div>
        <label>Ingredients, one per line</label>
        <textarea name="ingredients" placeholder="6 Granny Smith apples&#10;1 cup plain flour&#10;125g butter">${esc(d.ingredients)}</textarea>
        <label>Method, one step per line</label>
        <textarea name="steps" placeholder="Heat the oven to 180°C.&#10;Peel and slice the apples.">${esc(d.steps)}</textarea>
        <label>Short description</label><input name="description" value="${esc(d.description)}">
        <label>Tags, separated by commas</label><input name="tags" value="${esc(d.tags)}" placeholder="Dessert, Christmas">
        <label>Photo of the dish (optional)</label>
        <div class="photo-pick">
          <div class="photo-prev" data-photo-preview style="${safeUrl(d.image) ? `background-image:url('${esc(safeUrl(d.image))}')` : ""}">${safeUrl(d.image) ? "" : '<ha-icon icon="mdi:image-outline"></ha-icon>'}</div>
          <div class="photo-btns">
            <label class="btn" style="margin:0"><ha-icon icon="mdi:camera"></ha-icon>Take photo
              <input type="file" accept="image/*" capture="environment" data-draft-photo style="display:none"></label>
            <label class="btn ghost" style="margin:0"><ha-icon icon="mdi:image-multiple"></ha-icon>Choose from phone
              <input type="file" accept="image/*" data-draft-photo style="display:none"></label>
          </div>
        </div>
        <input name="image" value="${esc(d.image)}" placeholder="…or paste a photo link https://…">
        <label>Notes and tips</label><textarea name="notes" style="min-height:70px">${esc(d.notes)}</textarea>
        <label class="toggle"><input type="checkbox" name="family" ${d.family ? "checked" : ""}> Family recipe</label>
        <label class="toggle"><input type="checkbox" name="gluten_free" ${d.gluten_free ? "checked" : ""}> 🌾 Gluten-free</label>
        ${s.error ? `<div class="err">${esc(s.error)}</div>` : ""}
        <div class="actions"><button class="btn" data-save-draft><ha-icon icon="mdi:content-save"></ha-icon>Save recipe</button></div>`;
    }

    bind() {
      const root = this.shadowRoot;
      const on = (sel, fn, ev = "click") => root.querySelectorAll(sel).forEach((el) => el.addEventListener(ev, (e) => fn(el, e)));
      on("[data-tab]", (el, e) => {
        e.preventDefault();
        const v = el.dataset.tab;
        if (v === "edit") return this.edit(null);
        this.s.have = null;
        if (v === "plan") this.s.plan = null;
        this.s.fromPlan = false;
        this.set({ view: v, error: "" });
        if (v === "list") this.load();
      });
      on("[data-input]", (el) => {
        this.s[el.dataset.input] = el.value;
        if (el.dataset.input === "filter" || el.dataset.input === "pickFilter") this.render();
        if (el.dataset.input === "query" && !this.s.query) this.set({ results: [] });
      }, "input");
      on("[data-input=query]", (el, e) => { if (e.key === "Enter") this.search().then(() => this.set({ searchedFor: this.s.query })); }, "keydown");
      on("[data-input=importUrl]", (el, e) => { if (e.key === "Enter") this.importUrl(); }, "keydown");
      on("[data-search]", () => this.search().then(() => this.set({ searchedFor: this.s.query })));
      on("[data-import]", () => this.importUrl());
      on("[data-open]", (el) => this.openSaved(el.dataset.open));
      on("[data-online]", (el) => this.openOnline(this.s.results.find((r) => r.online_id === el.dataset.online)));
      on("[data-cat]", (el) => this.set({ cat: this.s.cat === el.dataset.cat ? "" : el.dataset.cat }));
      on("[data-family]", () => this.set({ onlyFamily: !this.s.onlyFamily }));
      on("[data-gf]", (el) => this.toggleGf(), "click");
      on("[data-mark-gf]", () => this.markGlutenFree());
      on("[data-gf-starters]", () => this.addGfStarters());
      on("[data-back]", () => this.set({ view: this.s.fromPlan ? "plan" : this.s.have ? "make" : this.s.online ? "online" : "list", recipe: null, fromPlan: false }));
      on("[data-cancel-edit]", () => this.openSaved(this.s.draft.id));
      on("[data-ing]", (el) => {
        const row = this.s.rows[Number(el.dataset.ing)];
        row.include = !row.include;
        this.render();
      });
      on("[data-step]", (el) => { const i = el.dataset.step; this.s.done[i] = !this.s.done[i]; this.render(); });
      on("[data-serv]", async (el) => {
        const cur = this.s.servings || this.s.recipe.servings || 4;
        const next = Math.max(1, Math.min(50, cur + Number(el.dataset.serv)));
        if (!this.s.recipe.servings) this.s.recipe = { ...this.s.recipe, servings: cur };
        this.s.servings = next;
        await this.loadRows();
      });
      on("[data-add]", () => this.addToList());
      on("[data-make]", () => this.whatCanIMake());
      on("[data-bought]", () => this.fillFromBought());
      on("[data-clear-have]", () => this.set({ haveText: "", made: null }));
      on("[data-surprise]", () => this.surpriseMe());
      on("[data-rate]", (el) => this.rate(Number(el.dataset.rate)));
      on("[data-cr]", (el) => {
        const box = this.shadowRoot.querySelector("[data-cooked-rating]");
        box.dataset.value = el.dataset.cr;
        box.querySelectorAll(".star").forEach((st, k) => st.classList.toggle("on", k < Number(el.dataset.cr)));
      });
      on("[data-cooked-open]", () => this.set({ cookedForm: true, planForm: false }));
      on("[data-cooked-cancel]", () => this.set({ cookedForm: false }));
      on("[data-cooked-save]", () => this.saveCooked());
      on("[data-plan-open]", () => this.set({ planForm: true, cookedForm: false }));
      on("[data-plan-cancel]", () => this.set({ planForm: false }));
      on("[data-plan-save]", () => this.addToPlan());
      on("[data-cost]", () => this.workOutCost());
      on("[data-scan]", (el) => this.scanPhoto(el.files && el.files[0]), "change");
      on("[data-paste-read]", () => this.readPasted());
      on("[data-draft-photo]", (el) => this.dishPhotoForDraft(el.files && el.files[0]), "change");
      on("[data-dish-photo]", (el) => this.dishPhotoForRecipe(el.files && el.files[0]), "change");
      on("[data-week]", (el, e) => {
        e.preventDefault();
        const d = Number(el.dataset.week);
        this.s.weekStart = d ? iso(addDays(new Date(this.s.weekStart + "T12:00"), d)) : iso(monday(new Date()));
        this.set({ plan: null, weekList: null, picker: null });
      });
      on("[data-plan-pick]", (el) => this.set({ picker: el.dataset.planPick, pickFilter: "", orderFor: null }));
      on("[data-pick-cancel]", () => this.set({ picker: null, takeawayEdit: false, taEditId: null }));
      on("[data-pick-takeaway]", (el) => { const [d, m] = this.s.picker.split("|"); this.planSet(d, m, null, null, el.dataset.pickTakeaway); });
      on("[data-ta-edit-open]", () => this.set({ takeawayEdit: !this.s.takeawayEdit, taEditId: null }));
      on("[data-ta-done]", () => this.set({ takeawayEdit: false, taEditId: null }));
      on("[data-ta-new]", () => this.set({ taEditId: null }));
      on("[data-ta-save]", () => this.saveTakeaway());
      on("[data-ta-edit]", (el) => this.set({ taEditId: el.dataset.taEdit }));
      on("[data-ta-del]", async (el) => {
        try { this.set({ takeaway: (await this.ws("takeaway_delete", { place_id: el.dataset.taDel })).places, taEditId: null }); }
        catch (e) { this.toast(e.message || String(e)); }
      });
      on("[data-plan-order]", (el) => this.set({ orderFor: el.dataset.planOrder, picker: null }));
      on("[data-order-close]", () => this.set({ orderFor: null }));
      on("[data-order-change]", (el) => this.set({ picker: el.dataset.orderChange, orderFor: null, pickFilter: "" }));
      on("[data-pick-recipe]", (el) => { const [d, m] = this.s.picker.split("|"); this.planSet(d, m, el.dataset.pickRecipe); });
      on("[data-pick-note]", () => {
        const note = this.shadowRoot.querySelector('[name="pick-note"]').value.trim();
        if (!note) return;
        const [d, m] = this.s.picker.split("|"); this.planSet(d, m, null, note);
      });
      on("[data-pick-surprise]", async () => {
        const [d, m] = this.s.picker.split("|");
        try {
          const r = await this.ws("surprise", { category: m === "Breakfast" ? "Breakfast" : "meal", gluten_free: this.s.gf });
          this.planSet(d, m, r.id);
        } catch (e) { this.toast(e.message || String(e)); }
      });
      on("[data-plan-clear]", (el, e) => { e.stopPropagation(); const [d, m] = el.dataset.planClear.split("|"); this.planSet(d, m, null); });
      on("[data-plan-open-recipe]", async (el) => {
        await this.openSaved(el.dataset.planOpenRecipe);
        this.s.fromPlan = true;
        const sv = Number(el.dataset.planServings);
        if (sv && this.s.recipe && sv !== this.s.servings) { this.s.servings = sv; await this.loadRows(); }
      });
      on("[data-plan-fill]", () => this.planFill());
      on("[data-bud-open]", () => this.set({ budgetForm: true, budgetResult: null, picker: null, orderFor: null, weekList: null }));
      on("[data-bud-cancel]", () => this.set({ budgetForm: false }));
      on("[data-bud-close]", () => this.set({ budgetResult: null }));
      on("[data-bud-again]", () => this.budgetAgain());
      on("[data-bud-edit]", () => this.set({ budgetForm: true, budgetResult: null, swapFor: null }));
      on("[data-swap]", (el) => { const i = Number(el.dataset.swap); this.set({ swapFor: this.s.swapFor === i ? null : i }); });
      on("[data-swap-pick]", (el) => this.budgetSwap(this.s.swapFor, el.dataset.swapPick));
      on("[data-bud-go]", () => this.planBudget());
      on("[data-bud-days]", (el) => {
        this.saveBudgetDraft();
        this.set({ budgetDays: Math.max(1, Math.min(14, this.budgetDefaults().days + Number(el.dataset.budDays))) });
      });
      on('[name="bud-from"]', () => { this.saveBudgetDraft(); this.render(); }, "change");
      on("[data-bud-people]", (el) => {
        this.saveBudgetDraft();
        this.set({ budgetPeople: Math.max(1, Math.min(20, this.budgetDefaults().people + Number(el.dataset.budPeople))) });
      });
      on("[data-week-list]", () => this.weekToList());
      on("[data-week-cancel]", () => this.set({ weekList: null }));
      on("[data-week-add]", () => this.addWeek());
      on("[data-week-ing]", (el) => { const x = this.s.weekList[Number(el.dataset.weekIng)]; x.include = !x.include; this.render(); });
      on("[data-cook-go]", (el) => this.cookGo(Number(el.dataset.cookGo)));
      on("[data-cook-close]", () => this.cookClose());
      on("[data-cook-ing]", () => { this.s.cook.showIng = !this.s.cook.showIng; this.render(); });
      on("[data-timer-start]", (el) => this.startTimer(Number(el.dataset.timerStart), el.dataset.timerLabel));
      on("[data-timer-stop]", (el) => this.stopTimer(el.dataset.timerStop));
      const cookEl = root.querySelector(".cook");
      if (cookEl) {
        let x0 = null;
        cookEl.addEventListener("touchstart", (e) => { x0 = e.touches[0].clientX; }, { passive: true });
        cookEl.addEventListener("touchend", (e) => {
          if (x0 == null) return;
          const dx = e.changedTouches[0].clientX - x0;
          if (Math.abs(dx) > 60) this.cookGo(dx < 0 ? 1 : -1);
          x0 = null;
        });
      }
      on("[data-make-cat]", (el) => this.set({ makeCat: el.dataset.makeCat }));
      on("[data-basics]", (el) => { this.s.basics = el.checked; }, "change");
      on("[data-online-toggle]", (el) => { this.s.makeOnline = el.checked; }, "change");
      on("[data-make-open]", (el) => { this.s.have = this.haveList(); this.openSaved(el.dataset.makeOpen, true); });
      on("[data-make-online]", (el) => {
        this.s.have = this.haveList();
        this.openOnline({ online_id: el.dataset.makeOnline, partial: true }, true);
      });
      on("[data-save-online]", () => this.saveRecipe(this.s.recipe, false));
      on("[data-save-family]", () => this.saveRecipe(this.s.recipe, true));
      on("[data-edit]", () => this.edit(this.s.recipe));
      on("[data-fav]", () => this.favourite());
      on("[data-cook]", () => this.cookMode());
      on("[data-delete]", () => this.deleteRecipe());
      on("[data-save-draft]", () => this.saveDraft());
    }
  }

  if (!customElements.get("grocery-saver-recipes-card")) {
    customElements.define("grocery-saver-recipes-card", GrocerySaverRecipesCard);
    window.customCards = window.customCards || [];
    window.customCards.push({
      type: "grocery-saver-recipes-card",
      name: "Grocery Saver recipes",
      description: "Family recipes and online recipes, with add-to-shopping-list.",
    });
  }
})();
