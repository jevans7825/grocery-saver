# Grocery Saver

A Home Assistant custom integration that prices your shopping list at
**Woolworths, Coles, Aldi and IGA** and tells you the cheapest single store, the
cheapest split across stores, and which items are on special.

## How it works

* Reads a to-do list (default `todo.shopping_list`) and re-prices it when the list changes, and every hour.
* Searches each store's website for every item and picks the cheapest product whose name contains all the words of the item.
  Be specific for better matches: `Full cream milk 2L`, `Weet-Bix 1.2kg`.
* **IGA** prices differ per store, so IGA is priced at one store you pick in the integration options ("IGA store number", default 21776 = IGA Condell Park). Numbers are the `retailerStoreId` values at igashop.com.au/api/storefront/stores. Like the other stores, only items on your lists and watch list are looked up.
* Quantities: `2 x Milk 2L`, `Milk 2L x2` or `Milk 2L (2)`.
* Search for a product on the dashboard (or `grocery_saver.search`) and tap a result to add it; it stays locked to that exact product at that store (`grocery_saver.add_search_result`). On lists that support descriptions you can also lock products by writing `coles=439693`, `woolworths=888137` `aldi=398689` or `iga=726347` in the description.
* **Specials check:** every price seen is remembered (change points, ~200 days). A special is only called a real deal if it's below the price the product usually sits at over the last 90 days (🔥 lowest in 90 days, ✅ below usual). Specials at the usual price, or with a "was" price never actually seen, are flagged ⚠️. Needs ~3 weeks of history per product before judging.
* **Woolworths prices by hand:** while Woolworths' online shop is down, *Woolies* on the Shopping card and *Woolworths* under ⋮ on the Watch card open an item's search on the temporary site (browse.woolworths.com.au). Type the price you see and it's used in comparisons until a normal lookup finds a newer one. The integration never fetches that site itself, because its terms don't allow automated access.
* **Watch list** (`todo.grocery_saver_watch_list`): the things you buy regularly. Priced every night at 3:17 am, so price history builds and `sensor.grocery_saver_watch_list_deals` lists genuine deals on your regulars. Services `watch_from_list`, `refresh_watch`, `add_item` (with optional `store` + `product_id` lock); `add_search_result` takes `target: watch`.
* **Different sizes:** if a store doesn't sell the size on your list (e.g. 3L milk), its closest size (within 4×) is used and compared on price per L / kg / each, flagged as e.g. "2L, not 3L".
* **Deal alerts:** set a notify service in the options (e.g. `mobile_app_my_phone`) to get a phone notification when a watched item becomes a genuine deal; the event `grocery_saver_new_deals` fires either way.
* **Similar products:** when nothing has every word (stores like Aldi use short names), a looser match is tried on the store's top results (first word must match) and flagged "similar".
* **Fix a match:** `select.grocery_saver_fix_a_match` + `grocery_saver.use_candidate` / `auto_match` let you lock the right product for any item at any store from the dashboard.
* Prices are cached for 12 hours per item (configurable), so only new items hit the stores.

## Entities

| Entity | State | Useful attributes |
|---|---|---|
| `sensor.grocery_saver_cheapest_split_total` | cheapest total using every store | `stores_used`, `split_by_store`, `unpriced` |
| `sensor.grocery_saver_<store>_total` | total at that store for the items it has | `priced`, `items_total`, `specials`, `like_for_like_total`, `working`, `error` |
| `sensor.grocery_saver_best_single_store` | store covering the most items, then cheapest | `total`, `priced` |
| `sensor.grocery_saver_savings_from_splitting` | saving vs buying everything at the best single store | |
| `sensor.grocery_saver_items_to_buy` | number of items | `rows` (per-item prices at every store), `specials` |
| `sensor.grocery_saver_search_results` | number of results from the last search | `query`, `status`, `results` |
| `text.grocery_saver_product_search` | type here to search all stores | |

Service `grocery_saver.refresh` (optional `clear_cache: true`).

A ready-made dashboard view is in [`dashboard/grocery-view.yaml`](dashboard/grocery-view.yaml) (needs Mushroom and card-mod).

## Recipes

Keep your family recipes in Home Assistant, find new ones online, and send any recipe's ingredients to the shopping list so they get priced.

* **Recipes card**: add a *Manual* card with `type: custom:grocery-saver-recipes-card` (the integration loads the card itself, no resource needed). Tabs: *My recipes* (search, tags, ❤️ family filter, ⭐ favourites), *Find recipes* (search [TheMealDB](https://www.themealdb.com) or paste a link from almost any recipe site: RecipeTin Eats, taste.com.au, BBC Good Food…), *Add* (type in a family recipe).
* **Recipe page**: change the serves and the ingredients scale; untick what you already have and tap *Add to shopping list*. Lines are turned into shop-friendly items (`2 cups plain flour` → `Plain flour`, `1 x 400g can diced tomatoes` → `Diced tomatoes 400g`, `3 carrots` → `3 x Carrots`); salt, pepper and water start unticked. Tap a step to tick it off; *Cook mode* keeps the screen awake.
* **What can I make?**: type what you have (`chicken, potatoes, onion`), pick a type (meal, breakfast, dessert…) and get saved and online recipes that use it, fewest missing ingredients first. Basics (oil, butter, flour, sugar, eggs, milk, garlic, spices) are assumed unless you untick that. Open one and the things you have start unticked, so *Add to shopping list* adds only what's missing. Service: `what_can_i_make`.
* **Meal plan** (*Plan* tab): breakfast, lunch and dinner for the week; tap a slot to pick a recipe, a **takeaway** place (starter list of local chains and food types, *Edit list* to add favourites with their own order link; tap a planned takeaway for Uber Eats / Menulog / DoorDash / website buttons) or write a note (Leftovers), 🎲 fills empty dinners (takeaway nights are left alone), *Shopping for the week* adds everything (merged) to the list (takeaway adds nothing). `calendar.grocery_saver_meal_plan` shows it on any calendar card; its `tonight` attribute names tonight's dinner (`Takeaway: El Jannah` on takeaway nights, with `tonight_takeaway` and `tonight_order_url`). Service `meal_plan_to_shopping_list`.
* **Plan to a budget** (*Plan* tab, 💰): type a budget, how many people, the start day and how many days (1 to 14), pick dinners / lunches and dinners / all meals, and it fills the week from your saved recipes sized for that many people, with the groceries for them under budget (each meal leaves enough for the cheapest possible rest of the week; better-rated recipes you haven't cooked lately are preferred). Shows the total against the budget and each meal's cost. *Swap* on any meal lists every priced recipe with its cost and the change to the total (red if it goes over), plus a free Leftovers night. 🎲 *Try different meals* re-picks while avoiding the last picks (with few recipes the same ones can come back). Meals an earlier budget plan picked are always re-picked; meals you picked yourself (including swaps) are kept. Takeaway nights and notes are left alone; meals already planned can be kept (their cost counts). The budget starts from your weekly grocery budget. Costs are whole packs at the cheapest store, so the real shop usually comes in a bit under. Planned meals show their cost on the plan. Service `meal_plan_budget` (budget, people, start, days, meals, keep, gluten_free).
* **Gluten-free**: recipes carry a 🌾 Gluten-free mark (tick it when editing, or it's set automatically when the name, tags or the website say gluten-free). The 🌾 *Gluten-free only* switch (remembered per phone) filters My recipes, Surprise me, the plan picker, Fill empty dinners and What can I make; the budget planner has its own tick box. A recipe page lists ingredients that usually contain gluten (flour, soy sauce, pasta, breadcrumbs, stock cubes, sausages…) with a swap: *Make it gluten-free* on unmarked recipes, *Check these are gluten-free* on marked ones, and *Mark gluten-free* when nothing is flagged. With the switch on, *Add gluten-free dinners from RecipeTin Eats* imports 14 checked recipes (13 dinners and flourless brownies; skips any already saved) and marks them gluten-free. Services `meal_plan_budget` and `what_can_i_make` take `gluten_free`.
* **Cost**: *Work out the cost* prices each ingredient at every store (cached prices first) and shows the total, per serve and cheapest store per item.
* **Scan a recipe**: on *Add*, take a photo of a recipe card or cookbook page; the AI already set up in HA (LLM Vision or AI Task) types it in for you to check.
* **Start cooking**: full screen, one big step at a time (swipe, arrow keys or buttons), tap to start timers found in the step ("bake 40 minutes"), screen stays awake.
* **Ratings and cooking log**: stars, *I cooked this* (with a note for next time), cooked count; 🎲 *Surprise me* favours well-rated recipes you haven't cooked lately.
* **What can I make** can fill in what you've bought in the last 2 weeks (ticked off the list or scanned receipts).
* Importing reads the schema.org recipe data that recipe sites publish for search engines. Only public websites can be imported.
* Recipes are stored in `.storage/grocery_saver.recipes`, so HA backups include them.
* Services: `recipe_to_shopping_list` (recipe name or id, optional `servings`), `recipe_import` (`url`), `recipe_search`, `recipe_save_online`.

## Caveats

The stores have no public API. This uses the same endpoints their websites use, which can change or be blocked
at any time; a store that fails is flagged (`working: false`) and its last known prices are kept.
Prices are online prices for the stores' default location. For personal use.
