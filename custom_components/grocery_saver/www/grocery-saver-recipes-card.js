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
  const safeUrl = (u) => (/^https?:\/\//i.test(u || "") ? u : "");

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
  .fav { position:absolute; top:6px; right:8px; color:#ffca28; --mdc-icon-size:20px; filter: drop-shadow(0 1px 2px rgba(0,0,0,.6)); }
  .empty { text-align:center; padding:30px 10px; color: var(--secondary-text-color); }
  .empty > ha-icon { --mdc-icon-size:48px; display:block; margin:0 auto 8px; opacity:.5; }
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
  .back { cursor:pointer; color: var(--secondary-text-color); display:inline-flex; align-items:center; gap:4px; margin-bottom:8px; font-size:14px; }
  `;

  class GrocerySaverRecipesCard extends HTMLElement {
    constructor() {
      super();
      this.attachShadow({ mode: "open" });
      this.s = {
        view: "list", recipes: [], loaded: false, filter: "", cat: "", onlyFamily: false,
        recipe: null, online: false, servings: null, rows: [], done: {},
        query: "", results: [], searching: false, importUrl: "", importing: false,
        draft: null, toast: "", error: "", busy: false,
        haveText: localStorage.getItem("gs_recipes_have") || "", makeCat: "", basics: true, makeOnline: true,
        making: false, made: null, have: null,
      };
    }

    setConfig(config) {
      this.config = { title: "Recipes", accent: "#e8743b", ...config };
    }

    static getStubConfig() { return { title: "Recipes" }; }
    getCardSize() { return 8; }
    getGridOptions() { return { columns: "full", rows: "auto" }; }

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
          online: this.s.makeOnline, basics: this.s.basics });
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
          <div class="chips">${types.map(([v, l]) => `<button class="chip ${s.makeCat === v ? "on" : ""}" data-make-cat="${v}">${l}</button>`).join("")}</div>
          <label class="toggle"><input type="checkbox" data-basics ${s.basics ? "checked" : ""}> I have the basics (oil, butter, flour, sugar, eggs, milk, garlic, spices)</label>
          <label class="toggle"><input type="checkbox" data-online-toggle ${s.makeOnline ? "checked" : ""}> Also search online recipes</label>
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
      this.s.draft = { ...recipe };
      if (!recipe.name) return this.set({ error: "Give the recipe a name" });
      delete recipe.saved; delete recipe.partial; delete recipe.saved_id;
      await this.saveRecipe(recipe);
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

    async favourite() {
      const r = await this.ws("favourite", { recipe_id: this.s.recipe.id, favourite: !this.s.recipe.favourite });
      this.set({ recipe: r });
      this.load();
    }

    async cookMode() {
      try {
        if (this._lock) { await this._lock.release(); this._lock = null; this.toast("Screen can sleep again"); }
        else { this._lock = await navigator.wakeLock.request("screen"); this.toast("👩‍🍳 Cook mode: screen stays on"); }
        this.render();
      } catch (e) { this.toast("This screen can't stay awake from the browser"); }
    }

    // ------------------------------------------------------------ rendering

    render() {
      if (!this.shadowRoot) return;
      const s = this.s;
      const c = this.config || {};
      const tabs = [["list", "My recipes"], ["make", "What can I make?"], ["online", "Find recipes"], ["edit", "Add"]];
      const active = s.view === "detail" ? (s.have ? "make" : s.online ? "online" : "list") : s.view;
      let body = "";
      if (s.view === "list") body = this.renderList();
      else if (s.view === "online") body = this.renderOnline();
      else if (s.view === "make") body = this.renderMake();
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
            ${s.error && !["edit", "online", "make"].includes(s.view) ? `<div class="err">${esc(s.error)}</div>` : ""}
            ${body}
            ${s.toast ? `<div class="toast">${esc(s.toast)}</div>` : ""}
          </div>
        </ha-card>`;
      this.bind();
      if (keepName) {
        const el = this.shadowRoot.querySelector(`[data-keep="${keepName}"]`);
        if (el) { el.focus(); try { el.setSelectionRange(caret, caret); } catch (e) { /* not a text box */ } }
      }
    }

    tile(r, online) {
      const meta = [mins((r.prep_minutes || 0) + (r.cook_minutes || 0)), r.family ? (r.author ? `From ${r.author}` : "Family") : r.source_name]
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
        && (!s.cat || r.category === s.cat) && (!s.onlyFamily || r.family));
      if (!s.recipes.length) {
        return `<div class="empty"><ha-icon icon="mdi:book-open-page-variant-outline"></ha-icon>
          No recipes yet.<br>Add a family recipe, or find one online.
          <div class="actions" style="justify-content:center"><button class="btn" data-tab="edit"><ha-icon icon="mdi:plus"></ha-icon>Add a family recipe</button>
          <button class="btn ghost" data-tab="online"><ha-icon icon="mdi:magnify"></ha-icon>Find recipes</button></div></div>`;
      }
      const count = (c) => s.recipes.filter((r) => r.category === c).length;
      const groups = CATS.map(([c]) => [c, list.filter((r) => r.category === c)]).filter(([, rs]) => rs.length);
      return `
        <input data-keep="filter" data-input="filter" placeholder="Search my recipes, tags or who it's from" value="${esc(s.filter)}">
        <div class="chips">
          <button class="chip ${!s.cat ? "on" : ""}" data-cat="">All ${s.recipes.length}</button>
          ${CATS.filter(([c]) => count(c)).map(([c, i]) => `<button class="chip ${s.cat === c ? "on" : ""}" data-cat="${c}">${i} ${c} ${count(c)}</button>`).join("")}
          <button class="chip ${s.onlyFamily ? "on" : ""}" data-family>❤️ Family</button>
        </div>
        ${groups.length ? groups.map(([c, rs]) => `<h3 class="cat">${catIcon(c)} ${c} <span class="sub">${rs.length}</span></h3>
          <div class="grid">${rs.map((r) => this.tile(r, false)).join("")}</div>`).join("") : `<div class="empty">Nothing matches.</div>`}`;
    }

    renderOnline() {
      const s = this.s;
      const google = s.query.trim() ? `https://www.google.com/search?q=${encodeURIComponent(s.query.trim() + " recipe")}` : "";
      return `
        <div class="box">
          <h3><ha-icon icon="mdi:magnify"></ha-icon>Search recipes</h3>
          <div class="row"><input data-keep="query" data-input="query" placeholder="e.g. lasagne, chicken, beef curry" value="${esc(s.query)}">
          <button class="btn" data-search style="flex:0">${s.searching ? '<span class="spin"></span>' : "Search"}</button></div>
          ${google ? `<div class="hint">Want more? <a href="${esc(google)}" target="_blank" rel="noreferrer">Search Google for "${esc(s.query.trim())} recipe"</a>, then paste the link below.</div>` : ""}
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
          ${r.prep_minutes ? `<span><ha-icon icon="mdi:knife"></ha-icon>Prep ${mins(r.prep_minutes)}</span>` : ""}
          ${r.cook_minutes ? `<span><ha-icon icon="mdi:stove"></ha-icon>Cook ${mins(r.cook_minutes)}</span>` : ""}
          ${total && r.prep_minutes && r.cook_minutes ? `<span><ha-icon icon="mdi:clock-outline"></ha-icon>${mins(total)}</span>` : ""}
          ${(r.tags || []).length ? `<span><ha-icon icon="mdi:tag-outline"></ha-icon>${esc(r.tags.join(", "))}</span>` : ""}
        </div>
        <div class="actions">
          ${s.online ? `<button class="btn" data-save-online><ha-icon icon="mdi:content-save"></ha-icon>Save to my recipes</button>
            <button class="btn ghost" data-save-family><ha-icon icon="mdi:heart"></ha-icon>Save as family recipe</button>`
          : `<button class="btn ghost" data-edit><ha-icon icon="mdi:pencil"></ha-icon>Edit</button>
            <button class="btn ghost" data-fav><ha-icon icon="mdi:${r.favourite ? "star" : "star-outline"}"></ha-icon>${r.favourite ? "Favourite" : "Favourite"}</button>
            <button class="btn ghost" data-cook><ha-icon icon="mdi:${this._lock ? "monitor-off" : "monitor"}"></ha-icon>${this._lock ? "Cook mode on" : "Cook mode"}</button>
            <button class="btn ghost" data-delete><ha-icon icon="mdi:delete-outline"></ha-icon>Delete</button>`}
        </div>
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
          </div>
          <div>
            <h3><ha-icon icon="mdi:chef-hat"></ha-icon>Method</h3>
            ${steps || '<div class="sub">No steps written down yet.</div>'}
            ${r.notes ? `<h3><ha-icon icon="mdi:note-text-outline"></ha-icon>Notes</h3><div class="notes">${esc(r.notes)}</div>` : ""}
          </div>
        </div>`;
    }

    renderEdit() {
      const s = this.s;
      const d = s.draft || {};
      return `
        ${d.id ? `<div class="back" data-cancel-edit><ha-icon icon="mdi:arrow-left"></ha-icon>Cancel</div>` : ""}
        <h2>${d.id ? `Edit ${esc(d.name)}` : "Add a recipe"}</h2>
        ${!d.id ? `<div class="hint">Type in a family recipe. To copy one from a website, use <a href="#" data-tab="online">Find recipes</a> and paste the link.</div>` : ""}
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
        <label>Photo link (optional)</label><input name="image" value="${esc(d.image)}" placeholder="https://…">
        <label>Notes and tips</label><textarea name="notes" style="min-height:70px">${esc(d.notes)}</textarea>
        <label class="toggle"><input type="checkbox" name="family" ${d.family ? "checked" : ""}> Family recipe</label>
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
        this.set({ view: v, error: "" });
        if (v === "list") this.load();
      });
      on("[data-input]", (el) => {
        this.s[el.dataset.input] = el.value;
        if (el.dataset.input === "filter") this.render();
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
      on("[data-back]", () => this.set({ view: this.s.have ? "make" : this.s.online ? "online" : "list", recipe: null }));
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
