"""Builds the Grocery Saver dashboard (grocery-view.yaml + grocery-dashboard.json).

Needs these frontend cards: button-card, card-mod (todo-list and markdown are built in).
Run: python dashboard/build.py
"""

import json
import pathlib

import yaml

HERE = pathlib.Path(__file__).parent
S = "sensor.grocery_saver_"
STORES = [("woolworths", "Woolworths", "#178841", "W"), ("coles", "Coles", "#e01a22", "C"), ("aldi", "Aldi", "#1d4fa3", "A"),
          ("iga", "IGA", "#e8590c", "I")]
COLOURS_JS = "{Woolworths:'#178841',Coles:'#e01a22',Aldi:'#1d4fa3',IGA:'#e8590c'}"

CARD_BASE = "border-radius: 18px; border: 1px solid var(--divider-color); box-shadow: none;"


def money_js(expr: str) -> str:
    return f"'$' + Number({expr} || 0).toFixed(2)"


hero = {
    "type": "custom:button-card",
    "entity": S + "cheapest_split_total",
    "show_icon": False, "show_name": False, "show_state": False,
    "tap_action": {"action": "none"},
    "custom_fields": {
        "label": "[[[ const u = entity.attributes.stores_used || []; return 'CHEAPEST BASKET · ' + u.length + (u.length === 1 ? ' STORE' : ' STORES'); ]]]",
        "total": f"[[[ return {money_js('entity.state')}; ]]]",
        "savings": f"""[[[
          const s = Number(states['{S}savings_from_splitting'].state || 0);
          return s > 0 ? 'Save $' + s.toFixed(2) + ' by splitting' : '';
        ]]]""",
        "sub": f"""[[[
          const a = entity.attributes, b = states['{S}best_single_store'];
          if (!a.items_total) return 'Add items to your shopping list to compare prices.';
          let t = a.items_priced + ' of ' + a.items_total + ' items priced';
          if (b && b.state && !['unknown','unavailable','None'].includes(b.state))
            t += ' · ' + b.state + ' alone covers ' + b.attributes.priced + ' for $' + Number(b.attributes.total || 0).toFixed(2);
          return t;
        ]]]""",
        "missing": "[[[ const u = entity.attributes.unpriced || []; return u.length ? 'Not found: ' + u.join(', ') : ''; ]]]",
    },
    "styles": {
        "card": [{"padding": "22px 24px"}, {"border-radius": "22px"}, {"border": "none"},
                 {"background": "linear-gradient(135deg, #0f5132 0%, #146c43 55%, #198754 100%)"}, {"color": "white"}],
        "grid": [{"grid-template-areas": '"label label" "total savings" "sub sub" "missing missing"'},
                 {"grid-template-columns": "1fr auto"}, {"row-gap": "4px"}, {"text-align": "left"}],
        "custom_fields": {
            "label": [{"font-size": "12px"}, {"letter-spacing": "0.12em"}, {"opacity": "0.8"}, {"justify-self": "start"}],
            "total": [{"font-size": "44px"}, {"font-weight": "700"}, {"line-height": "1.1"}, {"justify-self": "start"}],
            "savings": [{"display": f"[[[ return Number(states['{S}savings_from_splitting'].state || 0) > 0 ? 'block' : 'none'; ]]]"}, {"align-self": "center"}, {"background": "rgba(255,255,255,0.16)"}, {"padding": "6px 12px"},
                        {"border-radius": "999px"}, {"font-size": "13px"}, {"--mdc-icon-size": "16px"}, {"white-space": "nowrap"}],
            "sub": [{"font-size": "14px"}, {"opacity": "0.9"}, {"justify-self": "start"}, {"white-space": "normal"}],
            "missing": [{"font-size": "12px"}, {"opacity": "0.7"}, {"justify-self": "start"}, {"white-space": "normal"}],
        },
    },
}


def store_card(key, name, colour, letter):
    ent = f"{S}{key}_total"
    return {
        "type": "custom:button-card",
        "entity": ent,
        "show_icon": False, "show_name": False, "show_state": False,
        "tap_action": {"action": "more-info"},
        "custom_fields": {
            "badge": f"<span>{letter}</span>",
            "name": name,
            "best": f"""[[[ const b = states['{S}best_single_store']; return b && b.state === '{name}' ? 'BEST' : ''; ]]]""",
            "total": f"[[[ return {money_js('entity.state')}; ]]]",
            "bar": """[[[
              const a = entity.attributes, n = a.items_total || 0, p = a.priced || 0;
              const pct = n ? Math.round(100 * p / n) : 0;
              return `<div style="height:6px;border-radius:3px;background:var(--divider-color);overflow:hidden">
                        <div style="height:100%;width:${pct}%;background:""" + colour + """"></div></div>`;
            ]]]""",
            "cover": """[[[
              const a = entity.attributes;
              if (a.working === false) return '<ha-icon icon="mdi:alert-circle-outline" style="--mdc-icon-size:14px;color:var(--warning-color)"></ha-icon> ' + (a.paused_until ? 'Paused · retrying' : 'Not reachable');
              return (a.priced || 0) + ' of ' + (a.items_total || 0) + ' items' + (a.specials ? ' · ' + a.specials + ' on special' : '') + (a.sizes_adjusted ? ' · ' + a.sizes_adjusted + ' smaller pack' + (a.sizes_adjusted > 1 ? 's' : '') + ' scaled up' : '');
            ]]]""",
        },
        "styles": {
            "card": [{"padding": "14px"}, {"position": "relative"}, {"border-radius": "18px"}, {"border": "1px solid var(--divider-color)"}, {"box-shadow": "none"},
                     {"border-top": f"4px solid {colour}"}],
            "grid": [{"grid-template-areas": '"badge best" "name name" "total total" "bar bar" "cover cover"'},
                     {"grid-template-columns": "26px 1fr"}, {"row-gap": "8px"}, {"column-gap": "8px"}, {"text-align": "left"}],
            "custom_fields": {
                "badge": [{"width": "26px"}, {"height": "26px"}, {"border-radius": "8px"}, {"background": colour}, {"color": "white"},
                          {"font-weight": "700"}, {"font-size": "13px"}, {"display": "flex"}, {"align-items": "center"}, {"justify-content": "center"}],
                "name": [{"font-weight": "600"}, {"justify-self": "start"}, {"align-self": "center"}, {"font-size": "13px"}, {"overflow": "visible"}, {"white-space": "normal"}],
                "best": [{"justify-self": "end"}, {"align-self": "center"}, {"display": f"[[[ const b = states['{S}best_single_store']; return b && b.state === '{name}' ? 'block' : 'none'; ]]]"},{"font-size": "10px"}, {"font-weight": "700"}, {"letter-spacing": "0.08em"}, {"color": colour},
                         {"border": f"1px solid {colour}"}, {"border-radius": "999px"}, {"padding": "2px 8px"}, {"align-self": "center"}],
                "total": [{"font-size": "26px"}, {"font-weight": "700"}, {"justify-self": "start"}],
                "bar": [{"width": "100%"}],
                "cover": [{"font-size": "12px"}, {"color": "var(--secondary-text-color)"}, {"justify-self": "start"}, {"white-space": "normal"}, {"line-height": "1.3"}],
            },
        },
    }


def search_row(n):
    r = f"(states['{S}search_results'].attributes.results || [])[{n - 1}] || {{}}"
    return {
        "type": "custom:button-card",
        "entity": S + "search_results",
        "show_icon": False, "show_name": False, "show_state": False,
        "triggers_update": [S + "search_results"],
        "visibility": [{"condition": "numeric_state", "entity": S + "search_results", "above": n - 0.5}],
        "tap_action": {"action": "perform-action", "perform_action": "grocery_saver.add_search_result", "data": {"index": n},
                       "haptic": "success"},
        "hold_action": {"action": "perform-action", "perform_action": "grocery_saver.add_search_result",
                        "data": {"index": n, "target": "watch"}, "haptic": "success"},
        "double_tap_action": {"action": "perform-action", "perform_action": "grocery_saver.add_search_result",
                              "data": {"index": n, "qty": 2}, "haptic": "success"},
        "custom_fields": {
            "img": f"""[[[ const r = {r};
              return r.image ? '<img src="' + r.image + '" style="width:56px;height:56px;object-fit:contain;background:#fff;border-radius:12px;display:block">'
                             : '<div style="width:56px;height:56px;border-radius:12px;background:var(--secondary-background-color);display:flex;align-items:center;justify-content:center"><ha-icon icon="mdi:image-off-outline"></ha-icon></div>'; ]]]""",
            "title": f"[[[ const r = {r}; return r.name || ''; ]]]",
            "meta": f"""[[[
              const r = {r}; const c = ({COLOURS_JS})[r.store] || 'var(--secondary-text-color)';
              let t = '<span style="color:' + c + ';font-weight:600">' + (r.store || '') + '</span>' + (r.unit ? ' · ' + r.unit : '');
              const v = {{great:['mdi:fire','#e8590c'], good:['mdi:check-decagram','#2f9e44'], not_a_deal:['mdi:alert-outline','#e67700']}}[r.verdict];
              if (v) t += '<br><span style="color:' + v[1] + '"><ha-icon icon="' + v[0] + '" style="--mdc-icon-size:13px"></ha-icon> ' + (r.reason || '') + '</span>';
              else if (r.special) t += '<br><span style="color:#e67700">On special · checking history</span>';
              return t;
            ]]]""",
            "price": f"[[[ const r = {r}; return '$' + Number(r.price || 0).toFixed(2); ]]]",
            "was": f"[[[ const r = {r}; return r.was ? '$' + Number(r.was).toFixed(2) : ''; ]]]",
            "add": '<ha-icon icon="mdi:plus-circle"></ha-icon>',
        },
        "styles": {
            "card": [{"padding": "12px 14px"}, {"border-radius": "14px"}, {"border": "1px solid var(--divider-color)"}, {"box-shadow": "none"}],
            "grid": [{"grid-template-areas": '"img title price add" "img meta was add"'},
                     {"grid-template-columns": "56px 1fr auto 30px"}, {"column-gap": "12px"}, {"row-gap": "2px"}, {"text-align": "left"}],
            "custom_fields": {
                "img": [{"align-self": "center"}],
                "title": [{"font-weight": "500"}, {"font-size": "14px"}, {"justify-self": "start"}, {"white-space": "normal"},
                          {"overflow": "hidden"}, {"display": "-webkit-box"}, {"-webkit-line-clamp": "2"}, {"-webkit-box-orient": "vertical"}],
                "meta": [{"font-size": "12px"}, {"color": "var(--secondary-text-color)"}, {"justify-self": "start"}, {"white-space": "normal"}],
                "price": [{"font-weight": "700"}, {"font-size": "16px"}, {"justify-self": "end"}],
                "was": [{"font-size": "12px"}, {"color": "var(--secondary-text-color)"}, {"text-decoration": "line-through"}, {"justify-self": "end"}],
                "add": [{"color": "var(--primary-color)"}, {"align-self": "center"}, {"--mdc-icon-size": "26px"}],
            },
        },
    }


def deal_row(n):
    d = f"(states['{S}watch_list_deals'].attributes.deals || [])[{n - 1}] || {{}}"
    return {
        "type": "custom:button-card",
        "entity": S + "watch_list_deals",
        "show_icon": False, "show_name": False, "show_state": False,
        "visibility": [{"condition": "numeric_state", "entity": S + "watch_list_deals", "above": n - 0.5}],
        "tap_action": {"action": "perform-action", "perform_action": "grocery_saver.add_item", "haptic": "success",
                       "data": {"item": f"[[[ const d = {d}; return d.item; ]]]",
                                "store": f"[[[ const d = {d}; return d.store; ]]]",
                                "product_id": f"[[[ const d = {d}; return String(d.product_id); ]]]"}},
        "custom_fields": {
            "img": f"""[[[ const d = {d}; return d.image ? '<img src="' + d.image + '" style="width:56px;height:56px;object-fit:contain;background:#fff;border-radius:12px;display:block">' : ''; ]]]""",
            "title": f"[[[ const d = {d}; return d.item || ''; ]]]",
            "meta": f"""[[[ const d = {d}; const n = {{woolworths:'Woolworths',coles:'Coles',aldi:'Aldi',iga:'IGA'}}[d.store] || d.store;
              const c = ({COLOURS_JS})[n] || 'inherit';
              const icon = d.verdict === 'great' ? '<ha-icon icon="mdi:fire" style="--mdc-icon-size:13px;color:#e8590c"></ha-icon> ' : '<ha-icon icon="mdi:check-decagram" style="--mdc-icon-size:13px;color:#2f9e44"></ha-icon> ';
              return '<span style="color:' + c + ';font-weight:600">' + n + '</span><br>' + icon + (d.reason || ''); ]]]""",
            "price": f"[[[ const d = {d}; return '$' + Number(d.price || 0).toFixed(2); ]]]",
            "was": f"[[[ const d = {d}; return d.usual ? 'usually $' + Number(d.usual).toFixed(2) : ''; ]]]",
            "add": '<ha-icon icon="mdi:cart-plus"></ha-icon>',
        },
        "styles": {
            "card": [{"padding": "12px 14px"}, {"border-radius": "14px"}, {"border": "1px solid var(--divider-color)"}, {"box-shadow": "none"},
                     {"background": "linear-gradient(90deg, rgba(232,89,12,0.08), transparent 60%)"}],
            "grid": [{"grid-template-areas": '"img title price add" "img meta was add"'},
                     {"grid-template-columns": "56px 1fr auto 30px"}, {"column-gap": "12px"}, {"row-gap": "2px"}, {"text-align": "left"}],
            "custom_fields": {
                "img": [{"align-self": "center"}],
                "title": [{"font-weight": "600"}, {"font-size": "14px"}, {"justify-self": "start"}, {"white-space": "normal"}],
                "meta": [{"font-size": "12px"}, {"color": "var(--secondary-text-color)"}, {"justify-self": "start"}, {"white-space": "normal"}],
                "price": [{"font-weight": "700"}, {"font-size": "16px"}, {"justify-self": "end"}, {"color": "var(--success-color, #2f9e44)"}],
                "was": [{"font-size": "11px"}, {"color": "var(--secondary-text-color)"}, {"justify-self": "end"}, {"white-space": "nowrap"}],
                "add": [{"color": "var(--primary-color)"}, {"align-self": "center"}, {"--mdc-icon-size": "24px"}],
            },
        },
    }


def fix_row(n):
    c = f"(states['select.grocery_saver_fix_a_match'].attributes.candidates || [])[{n - 1}] || {{}}"
    return {
        "type": "custom:button-card",
        "entity": "select.grocery_saver_fix_a_match",
        "show_icon": False, "show_name": False, "show_state": False,
        "visibility": [{"condition": "state", "entity": "select.grocery_saver_fix_a_match", "state_not": "Choose an item…"}],
        "styles": {
            "card": [{"padding": "10px 12px"}, {"border-radius": "14px"}, {"box-shadow": "none"},
                     {"display": f"[[[ const c = {c}; return c.name ? 'block' : 'none'; ]]]"},
                     {"border": f"[[[ const c = {c}; return c.current ? '2px solid var(--success-color, #2f9e44)' : '1px solid var(--divider-color)'; ]]]"}],
            "grid": [{"grid-template-areas": '"img title price" "img meta tag"'},
                     {"grid-template-columns": "48px 1fr auto"}, {"column-gap": "12px"}, {"row-gap": "2px"}, {"text-align": "left"}],
            "custom_fields": {
                "img": [{"align-self": "center"}],
                "title": [{"font-weight": "500"}, {"font-size": "13px"}, {"justify-self": "start"}, {"white-space": "normal"}],
                "meta": [{"font-size": "12px"}, {"color": "var(--secondary-text-color)"}, {"justify-self": "start"}, {"white-space": "normal"}],
                "price": [{"font-weight": "700"}, {"justify-self": "end"}],
                "tag": [{"font-size": "11px"}, {"justify-self": "end"}, {"color": "var(--success-color, #2f9e44)"}, {"font-weight": "600"}],
            },
        },
        "tap_action": {"action": "perform-action", "perform_action": "grocery_saver.use_candidate", "data": {"index": n}, "haptic": "success"},
        "custom_fields": {
            "img": f"""[[[ const c = {c}; return c.image ? '<img src="' + c.image + '" style="width:48px;height:48px;object-fit:contain;background:#fff;border-radius:10px;display:block">' : ''; ]]]""",
            "title": f"[[[ const c = {c}; return c.name || ''; ]]]",
            "meta": f"""[[[ const c = {c}; const col = ({COLOURS_JS})[c.store] || 'inherit'; return '<span style="color:' + col + ';font-weight:600">' + (c.store || '') + '</span>' + (c.unit ? ' · ' + c.unit : ''); ]]]""",
            "price": f"[[[ const c = {c}; return c.price ? '$' + Number(c.price).toFixed(2) : ''; ]]]",
            "tag": f"[[[ const c = {c}; return c.pinned ? 'LOCKED' : (c.current ? 'IN USE' : ''); ]]]",
        },
    }


fix_note = {
    "type": "markdown", "text_only": True,
    "content": """{% set e = 'select.grocery_saver_fix_a_match' %}<small>{% if is_state(e, 'Choose an item…') %}Wrong product picked for something? Choose the item and tap the right product at any store. It stays locked to that product.{% elif state_attr(e,'loading') %}<ha-icon icon="mdi:loading"></ha-icon> Loading products…{% else %}Green outline = product in use. Tap another to lock it in for that store.{% endif %}</small>""",
}


watch_note = {
    "type": "markdown", "text_only": True,
    "content": """{% set a = states.sensor.grocery_saver_watch_list_deals.attributes if states.sensor.grocery_saver_watch_list_deals else {} %}<small>{% if a.pending %}<ha-icon icon="mdi:timer-sand"></ha-icon> On special, still learning the usual price: {{ a.pending | join(', ') }}<br>{% endif %}{% for f in (a.fake or [])[:5] %}<ha-icon icon="mdi:alert-outline" style="color:#e67700"></ha-icon> {{ f.item }} at {{ {'woolworths':'Woolworths','coles':'Coles','aldi':'Aldi','iga':'IGA'}.get(f.store, f.store) }}: {{ f.reason }}<br>{% endfor %}A deal only counts when the price is below what it usually costs over 90 days, so fake "specials" don't fool you.</small>""",
}


def pill(icon, name, action, data=None):
    return {
        "type": "custom:button-card", "icon": icon, "name": name, "layout": "icon_name",
        "tap_action": {"action": "perform-action", "perform_action": action, "haptic": "light", **({"data": data} if data else {})},
        "styles": {"card": [{"padding": "10px 14px"}, {"border-radius": "999px"}, {"border": "1px solid var(--divider-color)"}, {"box-shadow": "none"}],
                   "icon": [{"width": "18px"}], "name": [{"font-size": "13px"}, {"justify-self": "start"}]},
    }


W = "sensor.grocery_saver_watch_list_deals"


def sort_chip(label, option):
    ent = "select.grocery_saver_watch_list_sort"
    return {
        "type": "custom:button-card", "entity": ent, "name": label, "show_icon": False, "show_state": False,
        "tap_action": {"action": "perform-action", "perform_action": "select.select_option", "haptic": "light",
                       "data": {"entity_id": ent, "option": option}},
        "styles": {"card": [{"padding": "8px 2px"}, {"border-radius": "999px"}, {"box-shadow": "none"},
                            {"border": f"[[[ return entity.state === '{option}' ? '2px solid #e8590c' : '1px solid var(--divider-color)'; ]]]"},
                            {"background": f"[[[ return entity.state === '{option}' ? '#e8590c' : 'none'; ]]]"},
                            {"color": f"[[[ return entity.state === '{option}' ? 'white' : 'var(--primary-text-color)'; ]]]"}],
                   "name": [{"font-size": "13px"}, {"font-weight": "600"}]},
    }


watch_sort_chips = {"type": "grid", "columns": 4, "square": False, "cards": [
    sort_chip("Deals", "Deals first"), sort_chip("A–Z", "A to Z"),
    sort_chip("Price", "Cheapest first"), sort_chip("Store", "By store")]}


def watch_row(n):
    r = f"(states['{W}'].attributes.rows || [])[{n - 1}] || {{}}"
    return {
        "type": "custom:button-card", "entity": W,
        "show_icon": False, "show_name": False, "show_state": False,
        "triggers_update": [W],
        "tap_action": {"action": "perform-action", "perform_action": "grocery_saver.add_item", "haptic": "success",
                       "data": {"item": f"[[[ const r = {r}; return r.item; ]]]",
                                "store": f"[[[ const r = {r}; return r.store_key || undefined; ]]]",
                                "product_id": f"[[[ const r = {r}; return r.product_id ? String(r.product_id) : undefined; ]]]"}},
        "hold_action": {"action": "perform-action", "perform_action": "grocery_saver.watch_remove", "haptic": "warning",
                        "data": {"item": f"[[[ const r = {r}; return r.uid; ]]]"},
                        "confirmation": {"text": f"[[[ const r = {r}; return 'Stop watching ' + r.item + '?'; ]]]"}},
        # Double-tap: load that item's products at every store and open the "Pick the product" page.
        "double_tap_action": {"action": "fire-dom-event", "haptic": "light", "browser_mod": {
            "service": "browser_mod.sequence", "data": {"sequence": [
                {"service": "select.select_option",
                 "data": {"entity_id": "select.grocery_saver_fix_a_match", "option": f"[[[ const r = {r}; return r.summary || r.item; ]]]"}},
                {"service": "browser_mod.navigate", "data": {"path": "/dashboard-groceries/fix"}},
            ]}}},
        "custom_fields": {
            "img": f"""[[[ const r = {r};
              return r.image ? '<img src="' + r.image + '" style="width:52px;height:52px;object-fit:contain;background:#fff;border-radius:12px;display:block">'
                : '<div style="width:52px;height:52px;border-radius:12px;background:var(--secondary-background-color);display:flex;align-items:center;justify-content:center"><ha-icon icon="' + (r.status === 'not_found' ? 'mdi:help-circle-outline' : 'mdi:timer-sand') + '" style="color:var(--secondary-text-color)"></ha-icon></div>'; ]]]""",
            "title": f"[[[ const r = {r}; return r.item || ''; ]]]",
            "meta": f"""[[[ const r = {r};
              if (r.status === 'checking') return 'Checking prices…';
              if (r.status === 'not_found') return '<span style="color:#e67700">Not found. Double-tap to pick the product</span>';
              const c = ({COLOURS_JS})[r.store] || 'inherit';
              let t = '<span style="color:' + c + ';font-weight:600">' + r.store + '</span>' + (r.unit ? ' · ' + r.unit : '');
              if (r.similar) t += ' · <span style="color:#e67700">' + (r.size_note || 'similar') + '</span>';
              if (r.paid) {{ const d = new Date(r.paid.date + 'T12:00:00');
                t += '<br>You paid $' + Number(r.paid.price).toFixed(2) + ' at ' + r.paid.store + ' on ' + d.toLocaleDateString(undefined, {{day: 'numeric', month: 'short'}}); }}
              if (r.saving) t += '<br><span style="color:#e8590c;font-weight:600">' + (r.verdict === 'great' ? '🔥 ' : '✓ ') + (r.reason || ('usually $' + Number(r.usual).toFixed(2))) + '</span>';
              return t; ]]]""",
            "price": f"[[[ const r = {r}; return r.price != null ? '$' + Number(r.price).toFixed(2) : ''; ]]]",
            "others": f"""[[[ const r = {r}; const p = r.prices || {{}};
              const L = {{woolworths:['W','#178841'], coles:['C','#e01a22'], aldi:['A','#1d4fa3'], iga:['I','#e8590c']}};
              return Object.keys(L).filter(k => p[k] != null).map(k =>
                '<span style="color:' + L[k][1] + ';font-weight:700">' + L[k][0] + '</span> ' + Number(p[k]).toFixed(2)).join('&nbsp; '); ]]]""",
        },
        "styles": {
            "card": [{"padding": "10px 12px"}, {"border-radius": "14px"}, {"box-shadow": "none"},
                     {"display": f"[[[ const r = {r}; return r.uid ? 'block' : 'none'; ]]]"},
                     {"border": f"[[[ const r = {r}; return r.saving ? '2px solid #e8590c' : '1px solid var(--divider-color)'; ]]]"},
                     {"background": f"[[[ const r = {r}; return r.saving ? 'linear-gradient(90deg, rgba(232,89,12,0.10), transparent 70%)' : 'none'; ]]]"}],
            "grid": [{"grid-template-areas": '"img title price" "img meta others"'},
                     {"grid-template-columns": "52px 1fr auto"}, {"column-gap": "12px"}, {"row-gap": "2px"}, {"text-align": "left"}],
            "custom_fields": {
                "img": [{"align-self": "center"}],
                "title": [{"font-weight": "600"}, {"font-size": "14px"}, {"justify-self": "start"}, {"white-space": "normal"}, {"text-align": "left"}],
                "meta": [{"font-size": "12px"}, {"color": "var(--secondary-text-color)"}, {"justify-self": "start"}, {"white-space": "normal"}, {"text-align": "left"}],
                "price": [{"font-weight": "700"}, {"font-size": "17px"}, {"justify-self": "end"}],
                "others": [{"font-size": "11px"}, {"justify-self": "end"}, {"align-self": "start"}, {"white-space": "nowrap"}],
            },
        },
    }


watch_head = {
    "type": "custom:button-card", "entity": W, "show_icon": False, "show_name": False, "show_state": False,
    "tap_action": {"action": "none"},
    "custom_fields": {
        "a": "[[[ const n = Number(entity.state || 0); return n ? n + (n === 1 ? ' genuine deal' : ' genuine deals') : 'No deals right now'; ]]]",
        "b": """[[[ const a = entity.attributes; if (a.running) return '<ha-icon icon="mdi:loading" style="--mdc-icon-size:14px"></ha-icon> Checking ' + (a.watching || 0) + ' items…';
               let t = 'Watching ' + (a.watching || 0) + ' items';
               if (a.last_run) { const m = Math.round((Date.now() - new Date(a.last_run)) / 60000);
                 t += ' · checked ' + (m < 60 ? m + ' min' : m < 1440 ? Math.round(m / 60) + ' h' : Math.round(m / 1440) + ' d') + ' ago'; }
               return t + ' · nightly at 3:17 am'; ]]]""",
        "c": "Tap: add to list · hold: stop watching · double-tap: pick product",
    },
    "styles": {
        "card": [{"padding": "14px 16px"}, {"border-radius": "18px"}, {"border": "none"}, {"box-shadow": "none"},
                 {"background": "linear-gradient(135deg, rgba(232,89,12,0.16), rgba(232,89,12,0.04))"}],
        "grid": [{"grid-template-areas": '"a" "b" "c"'}, {"row-gap": "2px"}, {"text-align": "left"}],
        "custom_fields": {"a": [{"font-size": "20px"}, {"font-weight": "700"}, {"justify-self": "start"}],
                          "b": [{"font-size": "13px"}, {"justify-self": "start"}],
                          "c": [{"font-size": "12px"}, {"color": "var(--secondary-text-color)"}, {"justify-self": "start"}]},
    },
}


L = "sensor.grocery_saver_shopping_list"
E = "sensor.grocery_saver_editing_item"


def mini_button(icon, action, data, label=None):
    """Small round button embedded inside a list row."""
    return {"card": {
        "type": "custom:button-card", "icon": icon, "show_name": False,
        "tap_action": {"action": "perform-action", "perform_action": action, "data": data, "haptic": "light"},
        "styles": {"card": [{"width": "34px"}, {"height": "34px"}, {"padding": "0"}, {"border-radius": "50%"},
                            {"border": "1px solid var(--divider-color)"}, {"box-shadow": "none"},
                            {"background": "var(--card-background-color)"}],
                   "icon": [{"width": "18px"}, {"color": "var(--primary-text-color)"}]},
    }}


def list_row(n):
    r = f"(states['{L}'].attributes.rows || [])[{n - 1}] || {{}}"
    uid = f"[[[ const r = {r}; return r.uid; ]]]"
    return {
        "type": "custom:button-card",
        "entity": L,
        "show_icon": False, "show_name": False, "show_state": False,
        "visibility": [{"condition": "numeric_state", "entity": L, "above": n - 0.5}],
        "tap_action": {"action": "perform-action", "perform_action": "grocery_saver.tick_item", "data": {"item": uid}, "haptic": "success"},
        "hold_action": {"action": "perform-action", "perform_action": "grocery_saver.edit_item", "data": {"item": uid}, "haptic": "medium"},
        "custom_fields": {
            "hdr": f"""[[[ const r = {r}; if (!r.header) return '';
              const c = ({COLOURS_JS})[r.group];
              const icon = c ? 'mdi:store' : (r.icon || 'mdi:cart-outline');
              return '<ha-icon icon="' + icon + '" style="--mdc-icon-size:16px;color:' + (c || 'var(--primary-color)') + '"></ha-icon> ' + r.group; ]]]""",
            "check": '<ha-icon icon="mdi:checkbox-blank-circle-outline"></ha-icon>',
            "name": f"[[[ const r = {r}; return r.name || ''; ]]]",
            "sub": f"""[[[ const r = {r}; const bits = [];
              if (r.note) bits.push(r.note);
              const at = states['{L}'].attributes.at_store;
              if (r.price != null) {{
                const c = ({COLOURS_JS})[r.store] || 'inherit';
                let t = '<span style="color:' + c + ';font-weight:600">' + r.store + '</span> $' + Number(r.price).toFixed(2);
                if (r.verdict === 'great') t += ' <ha-icon icon="mdi:fire" style="--mdc-icon-size:13px;color:#e8590c"></ha-icon>';
                else if (r.special) t += ' <ha-icon icon="mdi:tag" style="--mdc-icon-size:13px;color:#2f9e44"></ha-icon>';
                bits.push(t);
                if (r.cheaper) bits.push('<span style="color:#e67700">$' + Number(r.cheaper.by).toFixed(2) + ' less at ' + r.cheaper.store + '</span>');
              }} else if (r.not_here) bits.push('<span style="color:#e67700">Not found at ' + at + '</span>');
              else if (r.name) bits.push('checking prices…');
              if (r.paid) bits.push('paid $' + Number(r.paid.price).toFixed(2) + (r.paid.store ? ' at ' + r.paid.store.split(' ')[0] : ''));
              return bits.join(' · '); ]]]""",
            "minus": mini_button("[[[ const r = " + r + "; return r.qty > 1 ? 'mdi:minus' : 'mdi:trash-can-outline'; ]]]",
                                 "grocery_saver.set_quantity", {"item": uid, "change": -1}),
            "qty": f"[[[ const r = {r}; return r.qty || 1; ]]]",
            "plus": mini_button("mdi:plus", "grocery_saver.set_quantity", {"item": uid, "change": 1}),
        },
        "styles": {
            "card": [{"padding": "8px 10px 8px 12px"}, {"border-radius": "14px"}, {"border": "1px solid var(--divider-color)"},
                     {"box-shadow": "none"}, {"overflow": "visible"}],
            "grid": [{"grid-template-areas": '"hdr hdr hdr hdr hdr" "check name minus qty plus" "check sub minus qty plus"'},
                     {"grid-template-columns": "26px 1fr 34px 28px 34px"}, {"column-gap": "8px"}, {"row-gap": "0"}, {"text-align": "left"}],
            "custom_fields": {
                "hdr": [{"display": f"[[[ const r = {r}; return r.header ? 'block' : 'none'; ]]]"}, {"justify-self": "start"},
                        {"font-size": "12px"}, {"font-weight": "700"}, {"letter-spacing": "0.06em"}, {"text-transform": "uppercase"},
                        {"color": "var(--secondary-text-color)"}, {"padding": "2px 0 8px"}, {"margin-bottom": "6px"},
                        {"border-bottom": "1px solid var(--divider-color)"}, {"width": "100%"}, {"text-align": "left"}],
                "check": [{"color": "var(--secondary-text-color)"}, {"align-self": "center"}, {"--mdc-icon-size": "24px"}],
                "name": [{"font-weight": "600"}, {"font-size": "15px"}, {"justify-self": "start"}, {"white-space": "normal"}, {"text-align": "left"}],
                "sub": [{"font-size": "12px"}, {"color": "var(--secondary-text-color)"}, {"justify-self": "start"}, {"white-space": "normal"}, {"text-align": "left"}],
                "minus": [{"align-self": "center"}],
                "plus": [{"align-self": "center"}],
                "qty": [{"align-self": "center"}, {"font-weight": "700"}, {"font-size": "16px"}],
            },
        },
    }


def store_chip(label, option, colour):
    return {
        "type": "custom:button-card", "entity": "select.grocery_saver_shopping_at", "name": label,
        "show_icon": False, "show_state": False,
        "tap_action": {"action": "perform-action", "perform_action": "select.select_option", "haptic": "light",
                       "data": {"entity_id": "select.grocery_saver_shopping_at", "option": option}},
        "styles": {"card": [{"padding": "12px 4px"}, {"border-radius": "999px"}, {"box-shadow": "none"},
                            {"border": f"[[[ return entity.state === '{option}' ? '2px solid {colour}' : '1px solid var(--divider-color)'; ]]]"},
                            {"background": f"[[[ return entity.state === '{option}' ? '{colour}' : 'none'; ]]]"},
                            {"color": f"[[[ return entity.state === '{option}' ? 'white' : 'var(--primary-text-color)'; ]]]"}],
                   "name": [{"font-size": "15px"}, {"font-weight": "600"}]},
    }


list_summary = {
    "type": "custom:button-card", "entity": L,
    "show_icon": False, "show_name": False, "show_state": False,
    "tap_action": {"action": "none"},
    "custom_fields": {
        "count": f"""[[[ const n = Number(entity.state || 0); return n ? n + (n === 1 ? ' thing' : ' things') + ' to buy' : 'All done!'; ]]]""",
        "est": f"""[[[ const a = entity.attributes; if (!a.priced) return '';
          return (a.at_store ? 'at ' + a.at_store + ' $' : 'about $') + Number(a.estimate || 0).toFixed(2) + (a.priced < Number(entity.state) && !a.at_store ? ' so far' : ''); ]]]""",
        "tip": f"""[[[ const a = entity.attributes;
          if (!a.at_store) {{
            const sp = states['{S}cheapest_split_total'];
            const cb = sp && !isNaN(Number(sp.state)) ? 'Cheapest basket $' + Number(sp.state).toFixed(2) + ' (sizes matched) · ' : '';
            return cb + 'Tap an item to tick it off · hold to edit';
          }}
          const bits = [];
          if ((a.at_missing || []).length) bits.push('<b>' + a.at_missing.length + ' not found at ' + a.at_store + '</b>: ' + a.at_missing.join(', '));
          if (a.at_cheaper_elsewhere > 0) bits.push('Splitting would save $' + Number(a.at_cheaper_elsewhere).toFixed(2) + ' (items marked in orange)');
          else bits.push('Nothing on your list is much cheaper elsewhere');
          return bits.join('<br>'); ]]]""",
    },
    "styles": {
        "card": [{"padding": "14px 16px"}, {"border-radius": "18px"}, {"border": "none"}, {"box-shadow": "none"},
                 {"background": "linear-gradient(135deg, rgba(25,135,84,0.14), rgba(25,135,84,0.04))"}],
        "grid": [{"grid-template-areas": '"count est" "tip tip"'}, {"grid-template-columns": "1fr auto"}, {"row-gap": "2px"}, {"text-align": "left"}],
        "custom_fields": {
            "count": [{"font-size": "20px"}, {"font-weight": "700"}, {"justify-self": "start"}],
            "est": [{"font-size": "14px"}, {"font-weight": "600"}, {"color": "var(--success-color, #2f9e44)"}, {"align-self": "center"}],
            "tip": [{"font-size": "12px"}, {"color": "var(--secondary-text-color)"}, {"justify-self": "start"}, {"white-space": "normal"}, {"line-height": "1.45"}],
        },
    },
}

# Price the whole list at one store (or the cheapest mix). Shares select.grocery_saver_shopping_at.
price_at_chips = {"type": "grid", "columns": 5, "square": False, "cards": [
    {**c, "styles": {**c["styles"], "card": [{"padding": "9px 2px"}] + c["styles"]["card"][1:],
                     "name": [{"font-size": "12.5px"}, {"font-weight": "600"}]}}
    for c in [store_chip("Cheapest", "Any store", "#198754"), store_chip("Aldi", "Aldi", "#1d4fa3"),
              store_chip("Woolies", "Woolworths", "#178841"), store_chip("Coles", "Coles", "#e01a22"),
              store_chip("IGA", "IGA", "#e8590c")]
]}


LISTS_JS = "const ls = (entity.attributes.lists || []); const shared = ls.filter(x => !x.owner); const mine = ls.find(x => x.owner && x.owner === user.id);"


def list_chip(n):
    """n = 0: main list, n = -1: my own list, n >= 1: the nth shared named list."""
    if n == 0:
        pick = "const x = shared[0];"
        key = "main"
    elif n == -1:
        pick = "const x = mine || {name: 'My list', key: 'mine', count: 0, active: false};"
        key = "mine"
    else:
        pick = f"const x = shared[{n}];"
        key = f"[[[ {LISTS_JS} const x = shared[{n}]; return x ? x.key : 'main'; ]]]"
    js = f"{LISTS_JS} {pick}"
    label = "'My list'" if n == -1 else "x.name"
    return {
        "type": "custom:button-card", "entity": L, "show_icon": False, "show_state": False,
        "triggers_update": [L],
        "name": f"[[[ {js} if (!x) return ''; return {label} + (x.count ? ' · ' + x.count : ''); ]]]",
        "tap_action": {"action": "perform-action", "perform_action": "grocery_saver.show_list", "haptic": "light",
                       "data": {"list": key}},
        "styles": {"card": [{"padding": "10px 6px"}, {"border-radius": "999px"}, {"box-shadow": "none"},
                            {"display": f"[[[ {js} return x ? 'block' : 'none'; ]]]"},
                            {"border": f"[[[ {js} return x && x.active ? '2px solid #7048e8' : '1px solid var(--divider-color)'; ]]]"},
                            {"background": f"[[[ {js} return x && x.active ? '#7048e8' : 'none'; ]]]"},
                            {"color": f"[[[ {js} return x && x.active ? 'white' : 'var(--primary-text-color)'; ]]]"}],
                   "name": [{"font-size": "14px"}, {"font-weight": "600"}, {"white-space": "nowrap"},
                            {"overflow": "hidden"}, {"text-overflow": "ellipsis"}]},
    }


list_chips = {"type": "grid", "columns": 3, "square": False,
              "cards": [list_chip(0), list_chip(-1), *[list_chip(n) for n in range(1, 8)]]}

new_list_box = {"type": "entities", "card_mod": {"style": f"ha-card {{ {CARD_BASE} }}"},
                "entities": [{"entity": "text.grocery_saver_new_shopping_list",
                              "name": "New list (e.g. Movie night)", "icon": "mdi:playlist-star"}]}

delete_list_pill = {
    **pill("mdi:playlist-remove", "x", "none"), "entity": L, "triggers_update": [L], "show_state": False,
    "name": "[[[ const a = entity.attributes; return a.list_key === 'main' ? 'The main list stays' : 'Hold to delete ' + a.list; ]]]",
    "tap_action": {"action": "none"},
    "hold_action": {"action": "perform-action", "perform_action": "grocery_saver.delete_list",
                    "data": {"list": "[[[ return entity.attributes.list_key; ]]]"},
                    "confirmation": {"text": "Delete this list and everything on it?"}},
}
delete_list_pill["styles"] = {**delete_list_pill["styles"], "card": [*delete_list_pill["styles"]["card"],
    {"opacity": "[[[ const a = entity.attributes; return a.list_key === 'main' ? '0.45' : '1'; ]]]"}]}


def dyn_pill(icon, name_js, action, data=None, dim_js=None):
    c = pill(icon, "x", action, data)
    c["name"] = name_js
    c["entity"] = L
    c["show_state"] = False
    c["triggers_update"] = [L]
    if dim_js:
        c["styles"]["card"].append({"opacity": dim_js})
    return c


list_tools = {"type": "grid", "columns": 3, "square": False, "cards": [
    {**dyn_pill("mdi:sort", "[[[ return entity.attributes.order === 'store' ? 'By store' : 'By aisle'; ]]]",
                "select.select_option",
                {"entity_id": "select.grocery_saver_shopping_list_order",
                 "option": "[[[ return entity.attributes.order === 'store' ? 'By aisle' : 'By cheapest store'; ]]]"}),
     "icon": "[[[ return entity.attributes.order === 'store' ? 'mdi:store' : 'mdi:sort-variant'; ]]]"},
    dyn_pill("mdi:undo", "[[[ return entity.attributes.last_ticked ? 'Undo' : 'Undo'; ]]]", "grocery_saver.undo_tick",
             dim_js="[[[ return entity.attributes.last_ticked ? '1' : '0.4'; ]]]"),
    dyn_pill("mdi:broom", "[[[ const t = entity.attributes.ticked || 0; return t ? 'Clear ' + t : 'Clear'; ]]]", "grocery_saver.clear_ticked",
             dim_js="[[[ return entity.attributes.ticked ? '1' : '0.4'; ]]]"),
]}

AISLES = [("produce", "Fruit & veg", "mdi:food-apple-outline"), ("meat", "Meat & seafood", "mdi:food-steak"),
          ("dairy", "Dairy, eggs & fridge", "mdi:cheese"), ("bakery", "Bakery", "mdi:baguette"),
          ("breakfast", "Breakfast & spreads", "mdi:bowl-mix-outline"), ("pantry", "Pantry", "mdi:pasta"),
          ("snacks", "Snacks & sweets", "mdi:cookie-outline"), ("drinks", "Drinks", "mdi:cup-outline"),
          ("frozen", "Frozen", "mdi:snowflake"), ("household", "Household & cleaning", "mdi:spray-bottle"),
          ("personal", "Health & beauty", "mdi:lotion-outline"), ("baby", "Baby", "mdi:baby-bottle-outline"),
          ("pet", "Pet", "mdi:paw"), ("other", "Other", "mdi:cart-outline")]
EDIT_VIS = [{"condition": "state", "entity": E, "state_not": "none"}]
EUID = f"[[[ return states['{E}'].attributes.uid; ]]]"


def aisle_chip(key, name, icon):
    return {
        "type": "custom:button-card", "entity": E, "icon": icon, "name": name, "show_state": False, "layout": "icon_name",
        "tap_action": {"action": "perform-action", "perform_action": "grocery_saver.set_aisle",
                       "data": {"item": EUID, "aisle": key}, "haptic": "light"},
        "styles": {"card": [{"padding": "8px 10px"}, {"border-radius": "999px"}, {"box-shadow": "none"},
                            {"border": f"[[[ return entity.attributes.aisle === '{key}' ? '2px solid var(--primary-color)' : '1px solid var(--divider-color)'; ]]]"},
                            {"background": f"[[[ return entity.attributes.aisle === '{key}' ? 'rgba(var(--rgb-primary-color),0.12)' : 'none'; ]]]"}],
                   "icon": [{"width": "16px"}], "name": [{"font-size": "12px"}, {"justify-self": "start"}, {"white-space": "normal"}, {"text-align": "left"}]},
    }


edit_panel = [
    {"type": "custom:button-card", "entity": E, "visibility": EDIT_VIS, "show_icon": False, "show_name": False, "show_state": False,
     "tap_action": {"action": "perform-action", "perform_action": "grocery_saver.edit_item", "data": {}},
     "custom_fields": {
         "t": "[[[ return 'Editing ' + (entity.attributes.name || ''); ]]]",
         "s": "[[[ return entity.attributes.note || 'Choose an aisle; it is remembered next time.'; ]]]",
         "x": '<ha-icon icon="mdi:close"></ha-icon>',
     },
     "styles": {"card": [{"padding": "12px 14px"}, {"border-radius": "14px"}, {"box-shadow": "none"},
                         {"border": "2px solid var(--primary-color)"}],
                "grid": [{"grid-template-areas": '"t x" "s x"'}, {"grid-template-columns": "1fr 30px"}, {"text-align": "left"}],
                "custom_fields": {"t": [{"font-weight": "700"}, {"justify-self": "start"}, {"white-space": "normal"}, {"text-align": "left"}],
                                  "s": [{"font-size": "12px"}, {"color": "var(--secondary-text-color)"}, {"justify-self": "start"}, {"white-space": "normal"}, {"text-align": "left"}],
                                  "x": [{"align-self": "center"}]}}},
    {"type": "grid", "columns": 2, "square": False, "visibility": EDIT_VIS, "cards": [aisle_chip(*a) for a in AISLES]},
    {"type": "grid", "columns": 2, "square": False, "visibility": EDIT_VIS, "cards": [
        {**pill("mdi:trash-can-outline", "Remove from list", "grocery_saver.set_quantity", {"item": EUID, "qty": 0}), "entity": E, "show_state": False},
        pill("mdi:check", "Done", "grocery_saver.edit_item", {}),
    ]},
]


def again_chip(n):
    g = f"(states['sensor.grocery_saver_buy_again'].attributes.suggestions || [])[{n - 1}] || {{}}"
    return {
        "type": "custom:button-card", "entity": "sensor.grocery_saver_buy_again", "show_icon": False, "show_name": False, "show_state": False,
        "visibility": [{"condition": "numeric_state", "entity": "sensor.grocery_saver_buy_again", "above": n - 0.5}],
        "tap_action": {"action": "perform-action", "perform_action": "grocery_saver.add_suggestion", "data": {"index": n}, "haptic": "success"},
        "custom_fields": {
            "p": '<ha-icon icon="mdi:plus-circle-outline"></ha-icon>',
            "n": f"[[[ const g = {g}; return g.name || ''; ]]]",
            "c": f"[[[ const g = {g}; return g.count > 1 ? '×' + g.count : ''; ]]]",
        },
        "styles": {"card": [{"padding": "8px 10px"}, {"border-radius": "12px"}, {"border": "1px dashed var(--divider-color)"}, {"box-shadow": "none"}],
                   "grid": [{"grid-template-areas": '"p n c"'}, {"grid-template-columns": "22px 1fr auto"}, {"column-gap": "6px"}],
                   "custom_fields": {"p": [{"color": "var(--primary-color)"}, {"--mdc-icon-size": "18px"}],
                                     "n": [{"font-size": "13px"}, {"justify-self": "start"}, {"white-space": "normal"}, {"text-align": "left"}],
                                     "c": [{"font-size": "11px"}, {"color": "var(--secondary-text-color)"}]}},
    }


MD_STYLE = {
    "card_mod": {
        "style": {
            ".": f"ha-card {{ {CARD_BASE} }}",
            "ha-markdown$": """
              table { width: 100%; border-collapse: collapse; font-size: 14px; }
              th { text-align: right; font-weight: 600; font-size: 12px; letter-spacing: .02em;
                   color: var(--secondary-text-color); padding: 6px 8px; border-bottom: 1px solid var(--divider-color); }
              th:first-child, td:first-child { text-align: left; }
              table:has(th) td:first-child { width: 40%; }
              td:not(:first-child) { white-space: nowrap; }
              a { color: var(--primary-text-color); text-decoration: none; font-weight: 500; }
              td { text-align: right; padding: 8px; border-bottom: 1px solid var(--divider-color); vertical-align: top; }
              tr:last-child td { border-bottom: none; }
              th:nth-child(2) { color: #178841; } th:nth-child(3) { color: #e01a22; } th:nth-child(4) { color: #1d4fa3; }
              strong { color: var(--success-color, #2f9e44); }
              h3 { margin: 14px 0 4px; font-size: 15px; }
              h3:first-child { margin-top: 0; }
              ha-icon { --mdc-icon-size: 16px; vertical-align: -2px; }
              td img { width: 44px; height: 44px; object-fit: contain; background: #fff; border-radius: 10px; float: left; margin: 0 10px 4px 0; }
              small { color: var(--secondary-text-color); }
            """,
        }
    }
}

VERDICT_ICON = ("{% set vi = {'great': '<ha-icon icon=\"mdi:fire\" style=\"color:#e8590c\"></ha-icon>', "
                "'good': '<ha-icon icon=\"mdi:check-decagram\" style=\"color:#2f9e44\"></ha-icon>', "
                "'not_a_deal': '<ha-icon icon=\"mdi:alert-outline\" style=\"color:#e67700\"></ha-icon>'} %}")

where_to_buy = {
    "type": "markdown", **MD_STYLE,
    "content": VERDICT_ICON + """
{% set by = state_attr('sensor.grocery_saver_cheapest_split_total','split_by_store') or {} %}
{% set col = {'Woolworths':'#178841','Coles':'#e01a22','Aldi':'#1d4fa3','IGA':'#e8590c'} %}
{% for store, items in by.items() %}
<h3><font color="{{ col.get(store, '') }}">●</font> {{ store }} <small>· {{ items|count }} item{{ 's' if items|count != 1 }} · ${{ '%.2f' | format(items | sum(attribute='line')) }}</small></h3>
<table>
{% for i in items | sort(attribute='item') -%}
<tr><td>{% if i.image %}<img src="{{ i.image }}">{% endif %}<a href="{{ i.url }}">{{ i.qty ~ ' × ' if i.qty > 1 }}{{ i.item }}</a> {{ vi.get(i.verdict, '') }}<br><small>{{ i.name }}{% if i.similar %} · <font color="#e67700">similar product</font>{% endif %}{% if i.size_note %} · <font color="#e67700">{{ i.size_note }}</font>{% endif %}</small></td><td>${{ '%.2f' | format(i.line) }}</td></tr>
{% endfor %}
</table>
{% else %}
<small>Add items to your shopping list and they'll be sorted by the store where each is cheapest.</small>
{% endfor %}
""",
}

# Four stores + item + gap is wide on a phone: tighter cells, and it scrolls sideways if still too wide.
COMPARE_STYLE = {"card_mod": {"style": {
    ".": MD_STYLE["card_mod"]["style"]["."],
    "ha-markdown$": MD_STYLE["card_mod"]["style"]["ha-markdown$"] + """
      :host { display: block; overflow-x: auto; }
      table { font-size: 12.5px; }
      th, td { padding: 5px 3px !important; }
      table:has(th) td:first-child { width: auto; min-width: 84px; }
      td small { font-size: 10.5px; }
      td:not(:first-child) { white-space: normal !important; min-width: 44px; }
    """}}}

comparison = {
    "type": "markdown", **COMPARE_STYLE,
    "content": VERDICT_ICON + """
{% set rows = state_attr('sensor.grocery_saver_items_to_buy','rows') or [] %}
{% set stores = [('woolworths','Woolies'),('coles','Coles'),('aldi','Aldi'),('iga','IGA')] %}
{% if rows %}
<table>
<tr><th>Item</th>{% for k,n in stores %}<th>{{ n }}</th>{% endfor %}<th>Gap</th></tr>
{% for r in rows | sort(attribute='save', reverse=true) -%}
<tr><td>{{ r.qty ~ ' × ' if r.qty > 1 }}{{ r.item }}</td>{% for k,n in stores %}{% set p = r.prices.get(k) %}<td>{% if p %}{% if r.cheapest == k %}<strong>${{ '%.2f' | format(p.line) }}</strong>{% else %}${{ '%.2f' | format(p.line) }}{% endif %} {{ vi.get(p.verdict, '') }}{% if p.unit %}<br><small>{{ p.unit }}</small>{% endif %}{% if p.similar %}<br><small><font color="#e67700">similar</font></small>{% endif %}{% if p.size_note %}<br><small><font color="#e67700">{{ p.size_note }}</font></small>{% endif %}{% else %}<small>—</small>{% endif %}</td>{% endfor %}<td>{{ '$%.2f' | format(r.save) if r.save > 0 else '' }}</td></tr>
{% endfor %}
</table>
<small>Cheapest price for each item in green. Where a store doesn't sell the size you asked for, its closest size is shown in orange and compared on price per litre or kilo. Gap is how much you save on that item versus the dearest store.</small>
{% else %}
<small>Nothing to compare yet.</small>
{% endif %}
""",
}

specials = {
    "type": "markdown", **MD_STYLE,
    "content": VERDICT_ICON + """
{% set a = 'sensor.grocery_saver_items_to_buy' %}
{% set sp = state_attr(a,'specials') or [] %}
{% set fk = state_attr(a,'fake_specials') or [] %}
{% set names = {'woolworths':'Woolworths','coles':'Coles','aldi':'Aldi','iga':'IGA'} %}
{% set real = sp | selectattr('verdict','in',['great','good']) | list %}
{% set new = sp | selectattr('verdict','eq','new') | list %}
{% if real or fk %}
<table>
{% for d in real %}<tr><td>{{ vi[d.verdict] }} <b>{{ d.item }}</b> at {{ names.get(d.store, d.store) }}<br><small>{{ d.reason }}</small></td><td>${{ '%.2f' | format(d.price) }}</td></tr>
{% endfor %}{% for d in fk %}<tr><td>{{ vi['not_a_deal'] }} {{ d.item }} at {{ names.get(d.store, d.store) }}<br><small>{{ d.reason }}</small></td><td>${{ '%.2f' | format(d.price) }}</td></tr>
{% endfor %}
</table>
{% endif %}
{% if new %}<small><ha-icon icon="mdi:timer-sand"></ha-icon> {{ new | count }} special{{ 's' if new|count != 1 }} still building price history: {{ new | map(attribute='item') | join(', ') }}</small>
{% endif %}
{% if not real and not fk and not new %}<small>No specials on your list right now.</small>
{% endif %}
<small><ha-icon icon="mdi:fire" style="color:#e8590c"></ha-icon> lowest in 90 days &nbsp; <ha-icon icon="mdi:check-decagram" style="color:#2f9e44"></ha-icon> below usual price &nbsp; <ha-icon icon="mdi:alert-outline" style="color:#e67700"></ha-icon> not really cheaper. Judged on what each product usually costs over 90 days, once there are 3 weeks of history.</small>
""",
}

search_status = {
    "type": "markdown", "text_only": True,
    "content": """{% set s = 'sensor.grocery_saver_search_results' %}{% set st = state_attr(s,'status') %}{% if st == 'searching' %}<ha-icon icon="mdi:loading"></ha-icon> Searching for <b>{{ state_attr(s,'query') }}</b>…{% elif st == 'done' and states(s)|int(0) == 0 %}No matches for <b>{{ state_attr(s,'query') }}</b>. Try fewer words.{% elif st == 'done' %}<small>{{ states(s) }} results, cheapest first. Tap: add to list · double-tap: add 2 · hold: watch price</small>{% endif %}{% for e in state_attr(s,'errors') or [] %}<br><small><ha-icon icon="mdi:alert-circle-outline"></ha-icon> {{ e }}</small>{% endfor %}""",
}

see_all_results = {
    **pill("mdi:format-list-bulleted", "x", "none"), "entity": S + "search_results", "show_state": False,
    "triggers_update": [S + "search_results"],
    "name": "[[[ return 'See all ' + entity.state + ' results'; ]]]",
    "tap_action": {"action": "navigate", "navigation_path": "/dashboard-groceries/search"},
    "visibility": [{"condition": "numeric_state", "entity": S + "search_results", "above": 12}],
}

status_note = {
    "type": "markdown", "text_only": True,
    "content": """{% set ns = namespace(bad=[]) %}{% for k in ['woolworths','coles','aldi','iga'] %}{% set e = 'sensor.grocery_saver_' ~ k ~ '_total' %}{% set pu = state_attr(e,'paused_until') %}{% if pu %}{% set ns.bad = ns.bad + [state_attr(e,'store') ~ ' paused until ' ~ (as_local(as_datetime(pu)).strftime('%-I:%M %p') | lower)] %}{% elif state_attr(e,'working') == false %}{% set ns.bad = ns.bad + [state_attr(e,'store') ~ ' not answering'] %}{% endif %}{% endfor %}{% if ns.bad %}<ha-alert alert-type="warning">{{ ns.bad | join(' · ') }}. Using their last known prices; they're tried again after that. The store's website blocked too many price checks, so the app backs off rather than push through.</ha-alert>{% endif %}<small>Online prices for each store's default location. Checked {{ relative_time(states.sensor.grocery_saver_cheapest_split_total.last_updated) }} ago.</small>""",
}

_unused_refresh_chip = {
    "type": "custom:button-card", "icon": "mdi:refresh", "name": "Refresh prices",
    "tap_action": {"action": "perform-action", "perform_action": "grocery_saver.refresh", "haptic": "light"},
    "layout": "icon_name",
    "styles": {"card": [{"padding": "10px 14px"}, {"border-radius": "999px"}, {"border": "1px solid var(--divider-color)"}, {"box-shadow": "none"}],
               "icon": [{"width": "18px"}], "name": [{"font-size": "13px"}, {"justify-self": "start"}]},
}


view = {
    "title": "List", "path": "groceries", "type": "sections", "max_columns": 3,
    "sections": [
        {"type": "grid", "cards": [
            hero,
            {"type": "grid", "columns": 2, "square": False, "cards": [store_card(*s) for s in STORES]},
            {"type": "grid", "columns": 2, "square": False, "cards": [
                pill("mdi:refresh", "Refresh prices", "grocery_saver.refresh"),
                {**pill("mdi:magnify", "Find a product", "none"),
                 "tap_action": {"action": "navigate", "navigation_path": "/dashboard-groceries/search"}},
            ]},
            status_note,
        ]},
        {"type": "grid", "cards": [
            {"type": "heading", "heading": "Shopping list", "icon": "mdi:format-list-checks"},
            list_chips,
            {"type": "heading", "heading": "Price my list at", "heading_style": "subtitle", "icon": "mdi:store-search-outline"},
            price_at_chips,
            list_summary,
            {"type": "entities", "card_mod": {"style": f"ha-card {{ {CARD_BASE} }}"},
             "entities": [{"entity": "text.grocery_saver_add_to_list", "name": "Add items (e.g. milk, 2 bread, eggs)", "icon": "mdi:playlist-plus"}]},
            list_tools,
            *edit_panel,
            *[list_row(n) for n in range(1, 41)],
            {"type": "heading", "heading": "Buy again", "heading_style": "subtitle", "icon": "mdi:history",
             "visibility": [{"condition": "numeric_state", "entity": "sensor.grocery_saver_buy_again", "above": 0.5}]},
            {"type": "grid", "columns": 2, "square": False, "cards": [again_chip(n) for n in range(1, 13)]},
        ]},
        {"type": "grid", "cards": [{"type": "heading", "heading": "Where to buy", "icon": "mdi:store-marker-outline"}, where_to_buy]},
    ],
}

# Search gets its own tab with room for every result (up to 60).
search_view = {
    "title": "Search", "path": "search", "type": "sections", "max_columns": 1,
    "sections": [{"type": "grid", "cards": [
        {"type": "heading", "heading": "Find a product", "icon": "mdi:magnify"},
        {"type": "entities", "card_mod": {"style": f"ha-card {{ {CARD_BASE} }}"},
         "entities": [{"entity": "text.grocery_saver_product_search", "name": "Search Woolworths, Coles, Aldi and IGA", "icon": "mdi:magnify"}]},
        search_status,
        *[search_row(n) for n in range(1, 61)],
    ]}],
}

# The whole watch list is one card (fast to load, sort and filter built in).
watch_view = {
    "title": "Watch", "path": "watch", "type": "sections", "max_columns": 1,
    "sections": [{"type": "grid", "cards": [{"type": "custom:grocery-saver-watch-card"}, watch_note]}],
}

compare_view = {
    "title": "Compare", "path": "compare", "type": "sections", "max_columns": 2,
    "sections": [
        {"type": "grid", "cards": [{"type": "heading", "heading": "Price history and when to buy", "icon": "mdi:chart-line"},
                                   {"type": "custom:grocery-saver-prices-card"}]},
        {"type": "grid", "cards": [{"type": "heading", "heading": "Price comparison", "icon": "mdi:compare-horizontal"}, comparison]},
        {"type": "grid", "cards": [{"type": "heading", "heading": "Specials check", "icon": "mdi:tag-check-outline"}, specials]},
        {"type": "grid", "cards": [
            {"type": "heading", "heading": "Fix a match", "icon": "mdi:swap-horizontal"},
            {"type": "entities", "card_mod": {"style": f"ha-card {{ {CARD_BASE} }}"},
             "entities": [{"entity": "select.grocery_saver_fix_a_match", "name": "Item"}]},
            fix_note,
            *[fix_row(n) for n in range(1, 16)],
            {**pill("mdi:auto-fix", "Back to automatic for this item", "grocery_saver.auto_match"),
             "visibility": [{"condition": "state", "entity": "select.grocery_saver_fix_a_match", "state_not": "Choose an item…"}]},
        ]},
    ],
}

receipts_view = {
    "title": "Receipts", "path": "receipts", "type": "panel",
    "cards": [{"type": "custom:grocery-saver-receipts-card"}],
}

# Opened by double-tapping a watch list item: pick the right product at each store.
fix_view = {
    "title": "Pick the product", "path": "fix", "icon": "mdi:swap-horizontal", "type": "sections", "max_columns": 1,
    "subview": True, "back_path": "/dashboard-groceries/watch",
    "sections": [{"type": "grid", "cards": [
        {"type": "heading", "heading": "Pick the product", "icon": "mdi:swap-horizontal"},
        {"type": "entities", "card_mod": {"style": f"ha-card {{ {CARD_BASE} }}"},
         "entities": [{"entity": "select.grocery_saver_fix_a_match", "name": "Item"}]},
        fix_note,
        *[fix_row(n) for n in range(1, 16)],
        {**pill("mdi:auto-fix", "Back to automatic for this item", "grocery_saver.auto_match"),
         "visibility": [{"condition": "state", "entity": "select.grocery_saver_fix_a_match", "state_not": "Choose an item…"}]},
    ]}],
}

SM = "sensor.grocery_saver_shop_mode"


def shop_row(n):
    r = f"(states['{SM}'].attributes.rows || [])[{n - 1}] || {{}}"
    return {
        "type": "custom:button-card", "entity": SM,
        "show_icon": False, "show_name": False, "show_state": False, "triggers_update": [SM],
        "visibility": [{"condition": "numeric_state", "entity": SM, "above": n - 0.5}],
        "tap_action": {"action": "perform-action", "perform_action": "grocery_saver.tick_item",
                       "data": {"item": f"[[[ const r = {r}; return r.uid; ]]]"}, "haptic": "success"},
        "custom_fields": {
            "hdr": f"""[[[ const r = {r}; if (!r.header) return '';
              return '<ha-icon icon="' + (r.icon || 'mdi:cart-outline') + '" style="--mdc-icon-size:20px;color:var(--primary-color)"></ha-icon> ' + r.group; ]]]""",
            "check": '<ha-icon icon="mdi:checkbox-blank-circle-outline"></ha-icon>',
            "name": f"[[[ const r = {r}; return r.name || ''; ]]]",
            "qty": f"[[[ const r = {r}; return r.qty > 1 ? '×' + r.qty : ''; ]]]",
            "sub": f"""[[[ const r = {r}; const b = [];
              if (r.note) b.push(r.note);
              if (r.price != null) {{ const c = ({COLOURS_JS})[r.store] || 'inherit';
                b.push('<span style="color:' + c + ';font-weight:600">' + r.store + '</span> $' + Number(r.price).toFixed(2) + (r.special ? ' 🏷️' : '')); }}
              return b.join(' · '); ]]]""",
        },
        "styles": {
            "card": [{"padding": "14px 14px"}, {"border-radius": "16px"}, {"border": "1px solid var(--divider-color)"}, {"box-shadow": "none"}],
            "grid": [{"grid-template-areas": '"hdr hdr hdr" "check name qty" "check sub qty"'},
                     {"grid-template-columns": "44px 1fr auto"}, {"column-gap": "12px"}, {"row-gap": "2px"}, {"text-align": "left"}],
            "custom_fields": {
                "hdr": [{"display": f"[[[ const r = {r}; return r.header ? 'block' : 'none'; ]]]"}, {"justify-self": "start"},
                        {"font-size": "15px"}, {"font-weight": "700"}, {"letter-spacing": "0.06em"}, {"text-transform": "uppercase"},
                        {"color": "var(--primary-color)"}, {"padding-bottom": "10px"}, {"margin-bottom": "8px"},
                        {"border-bottom": "2px solid var(--divider-color)"}, {"width": "100%"}, {"text-align": "left"}],
                "check": [{"--mdc-icon-size": "38px"}, {"color": "var(--secondary-text-color)"}, {"align-self": "center"}],
                "name": [{"font-size": "21px"}, {"font-weight": "600"}, {"justify-self": "start"}, {"white-space": "normal"},
                         {"text-align": "left"}, {"line-height": "1.25"}],
                "qty": [{"font-size": "22px"}, {"font-weight": "800"}, {"color": "var(--primary-color)"}, {"align-self": "center"}],
                "sub": [{"font-size": "14px"}, {"color": "var(--secondary-text-color)"}, {"justify-self": "start"}, {"white-space": "normal"}, {"text-align": "left"}],
            },
        },
    }


shop_head = {
    "type": "custom:button-card", "entity": SM, "show_icon": False, "show_name": False, "show_state": False,
    "tap_action": {"action": "none"},
    "custom_fields": {
        "l": "[[[ const l = states['sensor.grocery_saver_shopping_list']; const a = l ? l.attributes : {}; return a.list_owner && a.list_owner === user.id ? 'My list' : (a.list || 'Main list'); ]]]",
        "a": "[[[ const n = Number(entity.state || 0); return n ? n + ' to get' : 'All done! 🎉'; ]]]",
        "b": "[[[ const a = entity.attributes; return a.estimate ? 'about $' + Number(a.estimate).toFixed(2) : ''; ]]]",
        "c": "[[[ const a = entity.attributes; return (a.shop_at ? 'Cheapest at ' + a.shop_at + ' · ' : '') + 'tap an item when it is in the trolley'; ]]]",
    },
    "styles": {
        "card": [{"padding": "18px 18px"}, {"border-radius": "20px"}, {"border": "none"}, {"color": "white"},
                 {"background": "linear-gradient(135deg, #0f5132 0%, #198754 100%)"}],
        "grid": [{"grid-template-areas": '"l l" "a b" "c c"'}, {"grid-template-columns": "1fr auto"}, {"row-gap": "4px"}, {"text-align": "left"}],
        "custom_fields": {"l": [{"font-size": "13px"}, {"font-weight": "700"}, {"text-transform": "uppercase"}, {"letter-spacing": "0.06em"}, {"opacity": "0.85"}, {"justify-self": "start"}],
                          "a": [{"font-size": "30px"}, {"font-weight": "800"}, {"justify-self": "start"}],
                          "b": [{"font-size": "18px"}, {"font-weight": "600"}, {"align-self": "center"}],
                          "c": [{"font-size": "13px"}, {"opacity": "0.9"}, {"justify-self": "start"}]},
    },
}

shop_elsewhere = {
    "type": "markdown",
    "visibility": [{"condition": "state", "entity": "select.grocery_saver_shopping_at", "state_not": "Any store"}],
    "content": """{% set e = state_attr('sensor.grocery_saver_shop_mode','elsewhere') or [] %}{% if e %}**Cheaper at other stores ({{ e|count }})**
{% for i in e %}
- {{ i.qty ~ ' × ' if i.qty > 1 }}{{ i.name }} · {{ i.store }} ${{ '%.2f' % i.price }}
{% endfor %}
<small>Tap "Any store" to show these here too.</small>{% else %}<small>Everything on your list is cheapest here (or not priced).</small>{% endif %}""",
}


def big_pill(icon, name, action, data=None, extra=None):
    c = pill(icon, name, action, data)
    c["styles"]["card"] = [{"padding": "16px"}, {"border-radius": "16px"}, {"border": "1px solid var(--divider-color)"}, {"box-shadow": "none"}]
    c["styles"]["name"] = [{"font-size": "16px"}, {"font-weight": "600"}]
    c["styles"]["icon"] = [{"width": "24px"}]
    return {**c, **(extra or {})}


# Each phone picks its own list and store (kept in the browser), so two people can
# shop from different lists at once. The old entity-based shop view is shop_view_global.
shop_view = {
    "title": "Shop", "path": "shop", "icon": "mdi:cart-outline", "type": "sections", "max_columns": 1,
    "sections": [{"type": "grid", "cards": [{"type": "custom:grocery-saver-shop-card",
                                             "grid_options": {"columns": "full"}}]}],
}

shop_view_global = {
    "title": "Shop", "path": "shop", "icon": "mdi:cart-outline", "type": "sections", "max_columns": 1,
    "sections": [{"type": "grid", "cards": [
        list_chips,
        shop_head,
        {"type": "grid", "columns": 5, "square": False, "cards": [
            store_chip("Any", "Any store", "#495057"), store_chip("Aldi", "Aldi", "#1d4fa3"),
            store_chip("Woolies", "Woolworths", "#178841"), store_chip("Coles", "Coles", "#e01a22"),
            store_chip("IGA", "IGA", "#e8590c")]},
        *[shop_row(n) for n in range(1, 61)],
        shop_elsewhere,
        {"type": "grid", "columns": 2, "square": False, "cards": [
            big_pill("mdi:undo", "Undo tick", "grocery_saver.undo_tick"),
            big_pill("mdi:broom", "Clear ticked", "grocery_saver.clear_ticked"),
        ]},
        {"type": "entities", "card_mod": {"style": f"ha-card {{ {CARD_BASE} }}"},
         "entities": [{"entity": "text.grocery_saver_add_to_list", "name": "Forgot something? Add it here", "icon": "mdi:playlist-plus"}]},
        {"type": "heading", "heading": "Buy again", "heading_style": "subtitle", "icon": "mdi:history",
         "visibility": [{"condition": "numeric_state", "entity": "sensor.grocery_saver_buy_again", "above": 0.5}]},
        {"type": "grid", "columns": 2, "square": False, "cards": [again_chip(n) for n in range(1, 9)]},
        {"type": "heading", "heading": "Lists", "heading_style": "subtitle", "icon": "mdi:format-list-group"},
        new_list_box,
        delete_list_pill,
    ]}],
}

if __name__ == "__main__":
    yaml.safe_dump(view, open(HERE / "grocery-view.yaml", "w"), sort_keys=False, allow_unicode=True, width=1000)
    json.dump({"views": [view, search_view, watch_view, compare_view, receipts_view, fix_view]}, open(HERE / "grocery-dashboard.json", "w"), ensure_ascii=False)
    json.dump({"title": "Shopping", "views": [shop_view]}, open(HERE / "shopping-dashboard.json", "w"), ensure_ascii=False)
    print("ok")
