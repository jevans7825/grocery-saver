"""Builds the Grocery Saver dashboard (grocery-view.yaml + grocery-dashboard.json).

Needs these frontend cards: button-card, card-mod (todo-list and markdown are built in).
Run: python dashboard/build.py
"""

import json
import pathlib

import yaml

HERE = pathlib.Path(__file__).parent
S = "sensor.grocery_saver_"
STORES = [("woolworths", "Woolworths", "#178841", "W"), ("coles", "Coles", "#e01a22", "C"), ("aldi", "Aldi", "#1d4fa3", "A")]
COLOURS_JS = "{Woolworths:'#178841',Coles:'#e01a22',Aldi:'#1d4fa3'}"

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
              return (a.priced || 0) + ' of ' + (a.items_total || 0) + ' items' + (a.specials ? ' · ' + a.specials + ' on special' : '');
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
            "meta": f"""[[[ const d = {d}; const n = {{woolworths:'Woolworths',coles:'Coles',aldi:'Aldi'}}[d.store] || d.store;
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
    "content": """{% set w = 'sensor.grocery_saver_watch_list_deals' %}{% set a = states[w].attributes if states[w] else {} %}<small>{% if (a.watching or 0) == 0 %}Add the things you buy regularly to your watch list below, or tap "Watch my shopping list". They're priced quietly every night at 3:17 am.{% elif a.running %}<ha-icon icon="mdi:loading"></ha-icon> Checking {{ a.watching }} items…{% else %}{{ states(w) }} genuine deal{{ 's' if states(w)|int(0) != 1 }} among {{ a.watching }} watched items{% if a.last_run %} · checked {{ relative_time(as_datetime(a.last_run)) }} ago{% endif %}. Tap a deal to add it to your list.{% endif %}{% if a.pending %}<br><ha-icon icon="mdi:timer-sand"></ha-icon> On special, still learning the usual price: {{ a.pending | join(', ') }}{% endif %}{% for f in (a.fake or [])[:5] %}<br><ha-icon icon="mdi:alert-outline" style="color:#e67700"></ha-icon> {{ f.item }} at {{ {'woolworths':'Woolworths','coles':'Coles','aldi':'Aldi'}.get(f.store, f.store) }}: {{ f.reason }}{% endfor %}</small>""",
}


def pill(icon, name, action, data=None):
    return {
        "type": "custom:button-card", "icon": icon, "name": name, "layout": "icon_name",
        "tap_action": {"action": "perform-action", "perform_action": action, "haptic": "light", **({"data": data} if data else {})},
        "styles": {"card": [{"padding": "10px 14px"}, {"border-radius": "999px"}, {"border": "1px solid var(--divider-color)"}, {"box-shadow": "none"}],
                   "icon": [{"width": "18px"}], "name": [{"font-size": "13px"}, {"justify-self": "start"}]},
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
{% set col = {'Woolworths':'#178841','Coles':'#e01a22','Aldi':'#1d4fa3'} %}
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

comparison = {
    "type": "markdown", **MD_STYLE,
    "content": VERDICT_ICON + """
{% set rows = state_attr('sensor.grocery_saver_items_to_buy','rows') or [] %}
{% set stores = [('woolworths','Woolies'),('coles','Coles'),('aldi','Aldi')] %}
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
{% set names = {'woolworths':'Woolworths','coles':'Coles','aldi':'Aldi'} %}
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

status_note = {
    "type": "markdown", "text_only": True,
    "content": """{% set ns = namespace(bad=[]) %}{% for k in ['woolworths','coles','aldi'] %}{% set e = 'sensor.grocery_saver_' ~ k ~ '_total' %}{% if state_attr(e,'working') == false %}{% set ns.bad = ns.bad + [state_attr(e,'store')] %}{% endif %}{% endfor %}<small>{% if ns.bad %}<ha-icon icon="mdi:alert-circle-outline"></ha-icon> {{ ns.bad | join(', ') }} not reachable right now; showing last known prices. {% endif %}Online prices for each store's default location. Checked {{ relative_time(states.sensor.grocery_saver_cheapest_split_total.last_updated) }} ago.</small>""",
}

_unused_refresh_chip = {
    "type": "custom:button-card", "icon": "mdi:refresh", "name": "Refresh prices",
    "tap_action": {"action": "perform-action", "perform_action": "grocery_saver.refresh", "haptic": "light"},
    "layout": "icon_name",
    "styles": {"card": [{"padding": "10px 14px"}, {"border-radius": "999px"}, {"border": "1px solid var(--divider-color)"}, {"box-shadow": "none"}],
               "icon": [{"width": "18px"}], "name": [{"font-size": "13px"}, {"justify-self": "start"}]},
}

view = {
    "title": "Groceries", "path": "groceries", "icon": "mdi:cart-percent", "type": "sections", "max_columns": 3,
    "sections": [
        {"type": "grid", "cards": [
            hero,
            {"type": "grid", "columns": 3, "square": False, "cards": [store_card(*s) for s in STORES]},
            pill("mdi:refresh", "Refresh prices", "grocery_saver.refresh"),
            status_note,
        ]},
        {"type": "grid", "cards": [
            {"type": "heading", "heading": "Find a product", "icon": "mdi:magnify",
             "badges": []},
            {"type": "entities", "card_mod": {"style": f"ha-card {{ {CARD_BASE} }}"},
             "entities": [{"entity": "text.grocery_saver_product_search", "name": "Search Woolworths, Coles and Aldi", "icon": "mdi:magnify"}]},
            search_status,
            *[search_row(n) for n in range(1, 13)],
        ]},
        {"type": "grid", "cards": [
            {"type": "heading", "heading": "Shopping list", "icon": "mdi:format-list-checks"},
            {"type": "todo-list", "entity": "todo.shopping_list", "hide_completed": True,
             "card_mod": {"style": f"ha-card {{ {CARD_BASE} }}"}},
            {"type": "markdown", "text_only": True,
             "content": "<small>Write quantities like \"2 x Milk 2L\" and include brand or size for better matches. Items added from search stay locked to that product; the other stores find their cheapest equivalent.</small>"},
        ]},
        {"type": "grid", "cards": [
            {"type": "heading", "heading": "Deals on your regulars", "icon": "mdi:tag-heart-outline"},
            watch_note,
            *[deal_row(n) for n in range(1, 9)],
            {"type": "grid", "columns": 2, "square": False, "cards": [
                pill("mdi:playlist-plus", "Watch my shopping list", "grocery_saver.watch_from_list"),
                pill("mdi:refresh", "Check now", "grocery_saver.refresh_watch"),
            ]},
            {"type": "todo-list", "entity": "todo.grocery_saver_watch_list", "hide_completed": True,
             "card_mod": {"style": f"ha-card {{ {CARD_BASE} }}"}},
            {"type": "markdown", "text_only": True,
             "content": "<small>Tick an item to stop watching it. Each item shows its cheapest store and price from the last check.</small>"},
        ]},
        {"type": "grid", "cards": [{"type": "heading", "heading": "Where to buy", "icon": "mdi:store-marker-outline"}, where_to_buy]},
        {"type": "grid", "cards": [
            {"type": "heading", "heading": "Fix a match", "icon": "mdi:swap-horizontal"},
            {"type": "entities", "card_mod": {"style": f"ha-card {{ {CARD_BASE} }}"},
             "entities": [{"entity": "select.grocery_saver_fix_a_match", "name": "Item"}]},
            fix_note,
            *[fix_row(n) for n in range(1, 16)],
            {**pill("mdi:auto-fix", "Back to automatic for this item", "grocery_saver.auto_match"),
             "visibility": [{"condition": "state", "entity": "select.grocery_saver_fix_a_match", "state_not": "Choose an item…"}]},
        ]},
        {"type": "grid", "cards": [{"type": "heading", "heading": "Specials check", "icon": "mdi:tag-check-outline"}, specials]},
        {"type": "grid", "cards": [{"type": "heading", "heading": "Price comparison", "icon": "mdi:compare-horizontal"}, comparison]},
    ],
}

if __name__ == "__main__":
    yaml.safe_dump(view, open(HERE / "grocery-view.yaml", "w"), sort_keys=False, allow_unicode=True, width=1000)
    json.dump({"views": [view]}, open(HERE / "grocery-dashboard.json", "w"), ensure_ascii=False)
    print("ok")
