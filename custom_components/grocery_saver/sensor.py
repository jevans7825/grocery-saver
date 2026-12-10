"""Sensors for Grocery Saver."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity, SensorEntityDescription, SensorStateClass
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .compare import STORE_NAMES, list_name_for
from .const import DOMAIN, device_info
from .coordinator import GrocerySaverCoordinator

BIG_ATTRS = frozenset({"split_by_store", "rows", "specials", "fake_specials", "unpriced", "results", "deals", "fake", "pending", "candidates", "suggestions", "aisles", "elsewhere", "lists"})


@dataclass(frozen=True, kw_only=True)
class GSDescription(SensorEntityDescription):
    value: Callable[[dict[str, Any]], Any]
    attrs: Callable[[dict[str, Any]], dict[str, Any]] = lambda d: {}
    money: bool = True


def _store_desc(store: str) -> GSDescription:
    name = STORE_NAMES[store]
    return GSDescription(
        key=f"{store}_total",
        name=f"{name} total",
        icon="mdi:cart",
        value=lambda d, s=store: d["store_totals"].get(s),
        attrs=lambda d, s=store: {
            "store": STORE_NAMES[s],
            "priced": d["store_priced"].get(s, 0),
            "items_total": d["items_total"],
            "specials": d["store_specials"].get(s, 0),
            "like_for_like_total": d["like_for_like"].get(s),
            "shelf_total": d.get("store_shelf_totals", {}).get(s),
            "sizes_adjusted": d.get("store_adjusted", {}).get(s, 0),
            "like_for_like_count": d["like_for_like_count"],
            "working": d["store_status"].get(s, {}).get("ok"),
            "error": d["store_status"].get(s, {}).get("error"),
            "paused_until": d["store_status"].get(s, {}).get("paused_until"),
        },
    )


COMMON = [
    GSDescription(
        key="cheapest_split",
        name="Cheapest split total",
        icon="mdi:cash-check",
        value=lambda d: d["split_total"],
        attrs=lambda d: {
            "items_priced": d["items_priced"],
            "items_total": d["items_total"],
            "stores_used": [STORE_NAMES[s] for s in d["stores_used"]],
            "split_by_store": {STORE_NAMES[s]: v for s, v in d["split_by_store"].items() if v},
            "unpriced": d["unpriced"],
        },
    ),
    GSDescription(
        key="savings",
        name="Savings from splitting",
        icon="mdi:piggy-bank",
        value=lambda d: d["savings_vs_single"],
        attrs=lambda d: {"compared_with": STORE_NAMES.get(d["best_single"] or "", None)},
    ),
    GSDescription(
        key="best_single_store",
        name="Best single store",
        icon="mdi:store",
        money=False,
        value=lambda d: STORE_NAMES.get(d["best_single"] or "", None),
        attrs=lambda d: {
            "total": d["store_totals"].get(d["best_single"]) if d["best_single"] else None,
            "priced": d["store_priced"].get(d["best_single"], 0) if d["best_single"] else 0,
            "items_total": d["items_total"],
        },
    ),
    GSDescription(
        key="items",
        name="Items to buy",
        icon="mdi:format-list-checks",
        money=False,
        value=lambda d: d["items_total"],
        attrs=lambda d: {
            "items_priced": d["items_priced"],
            "rows": d["rows"],
            "specials": d["specials"],
            "fake_specials": d["fake_specials"],
        },
    ),
]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    coordinator: GrocerySaverCoordinator = entry.runtime_data
    descs = COMMON + [_store_desc(s) for s in coordinator.stores]
    entities: list[SensorEntity] = [GrocerySaverSensor(coordinator, entry, d) for d in descs]
    entities.append(SearchResultsSensor(coordinator, entry))
    entities.append(WatchDealsSensor(coordinator, entry))
    entities += [ShoppingListSensor(coordinator, entry), BuyAgainSensor(coordinator, entry),
                 EditingSensor(coordinator, entry), GrocerySpendSensor(coordinator, entry),
                 WeekSpendSensor(coordinator, entry), ShopModeSensor(coordinator, entry)]
    async_add_entities(entities)


class GrocerySaverSensor(CoordinatorEntity[GrocerySaverCoordinator], SensorEntity):
    _attr_has_entity_name = True
    _unrecorded_attributes = BIG_ATTRS
    entity_description: GSDescription

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry, desc: GSDescription) -> None:
        super().__init__(coordinator)
        self.entity_description = desc
        self._attr_unique_id = f"{entry.entry_id}_{desc.key}"
        if desc.money:
            self._attr_device_class = SensorDeviceClass.MONETARY
            self._attr_native_unit_of_measurement = "AUD"
            self._attr_suggested_display_precision = 2
        elif desc.key == "items":
            self._attr_state_class = SensorStateClass.MEASUREMENT
            self._attr_native_unit_of_measurement = "items"
        self._attr_device_info = device_info(entry.entry_id)

    @property
    def native_value(self) -> Any:
        if not self.coordinator.data:
            return None
        return self.entity_description.value(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if not self.coordinator.data:
            return {}
        return self.entity_description.attrs(self.coordinator.data)


class SearchResultsSensor(CoordinatorEntity[GrocerySaverCoordinator], SensorEntity):
    """Results of the last product search."""

    _attr_has_entity_name = True
    _attr_name = "Search results"
    _attr_icon = "mdi:text-search"
    _unrecorded_attributes = BIG_ATTRS

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_search_results"
        self._attr_device_info = device_info(entry.entry_id)

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> int:
        return len(self.coordinator.search_results)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self.coordinator
        return {
            "query": c.search_query,
            "status": c.search_state,
            "errors": c.search_errors,
            "results": [
                {
                    "n": i + 1,
                    "store": STORE_NAMES.get(p.store, p.store),
                    "name": p.name,
                    "list_name": list_name_for(p),
                    "price": p.price,
                    "unit": p.unit_price,
                    "was": p.was_price,
                    "special": p.on_special,
                    "url": p.url,
                    "image": p.image,
                    **{k: v for k, v in c.search_verdicts.get(f"{p.store}:{p.product_id}", {}).items()
                       if k in ("verdict", "usual", "low", "reason", "tracked_days")},
                }
                for i, p in enumerate(c.search_results)
            ],
        }


class WatchDealsSensor(CoordinatorEntity[GrocerySaverCoordinator], SensorEntity):
    """Genuine deals on the watch list right now."""

    _attr_has_entity_name = True
    _attr_name = "Watch list deals"
    _attr_icon = "mdi:tag-heart-outline"
    _attr_native_unit_of_measurement = "deals"
    _unrecorded_attributes = BIG_ATTRS

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_watch_deals"
        self._attr_device_info = device_info(entry.entry_id)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.add_watch_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> int:
        return len(self.coordinator.watch_result.get("deals", []))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        r = self.coordinator.watch_result
        return {
            "watching": len(self.coordinator.watch),
            "last_run": r.get("last_run"),
            "running": self.coordinator.watch_running,
            "deals": r.get("deals", []),
            "fake": r.get("fake", []),
            "pending": r.get("pending", []),
            "rows": self.coordinator.watch_view(),
        }


class _ListSensor(CoordinatorEntity[GrocerySaverCoordinator], SensorEntity):
    """Base for sensors that follow the shopping list view."""

    _attr_has_entity_name = True
    _unrecorded_attributes = BIG_ATTRS
    _key = ""

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_{self._key}"
        self._attr_device_info = device_info(entry.entry_id)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.add_list_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return True


class ShoppingListSensor(_ListSensor):
    """The shopping list grouped by aisle (or by cheapest store), with prices."""

    _attr_name = "Shopping list"
    _attr_icon = "mdi:format-list-checks"
    _attr_native_unit_of_measurement = "items"
    _key = "shopping_list"

    @property
    def native_value(self) -> int:
        return len(self.coordinator.list_rows)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self.coordinator
        rows = c.list_rows
        priced = [r["price"] for r in rows if r.get("price") is not None]
        return {
            "rows": rows,
            "order": c.list_order,
            "ticked": c.list_done,
            "last_ticked": c.last_ticked["summary"] if c.last_ticked else None,
            "estimate": round(sum(priced), 2),
            "priced": len(priced),
            "groups": len({r["group"] for r in rows}),
            **c.list_store_summary(),
            **_list_attrs(c),
        }


class BuyAgainSensor(_ListSensor):
    """Things you often buy that aren't on the list right now."""

    _attr_name = "Buy again"
    _attr_icon = "mdi:history"
    _attr_native_unit_of_measurement = "items"
    _key = "buy_again"

    @property
    def native_value(self) -> int:
        return len(self.coordinator.suggestions())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"suggestions": self.coordinator.suggestions()}


class EditingSensor(_ListSensor):
    """The list item being edited on the dashboard ("none" when closed)."""

    _attr_name = "Editing item"
    _attr_icon = "mdi:pencil"
    _key = "editing_item"

    @property
    def native_value(self) -> str:
        r = self.coordinator.editing()
        return r["summary"] if r else "none"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        from .shopping import AISLE_ICONS, AISLE_KEYS, AISLE_LABELS

        r = self.coordinator.editing() or {}
        return {
            "uid": r.get("uid"), "name": r.get("name"), "qty": r.get("qty"), "aisle": r.get("aisle"),
            "note": r.get("note"),
            "aisles": [{"key": k, "name": AISLE_LABELS[k], "icon": AISLE_ICONS[k]} for k in AISLE_KEYS],
        }


class GrocerySpendSensor(CoordinatorEntity[GrocerySaverCoordinator], SensorEntity):
    """What the scanned receipts add up to this month."""

    _attr_has_entity_name = True
    _attr_name = "Grocery spend this month"
    _attr_icon = "mdi:receipt-text-outline"
    _attr_device_class = SensorDeviceClass.MONETARY
    _attr_native_unit_of_measurement = "AUD"
    _attr_suggested_display_precision = 2
    _unrecorded_attributes = BIG_ATTRS | {"last_receipt", "by_store", "by_aisle", "months"}

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_grocery_spend_month"
        self._attr_device_info = device_info(entry.entry_id)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        book = getattr(self.coordinator, "receipts", None)
        if book is not None:
            self.async_on_remove(book.add_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return getattr(self.coordinator, "receipts", None) is not None

    @property
    def native_value(self) -> float:
        from homeassistant.util import dt as dt_util

        return self.coordinator.receipts.month_spend(dt_util.now().strftime("%Y-%m"))[0]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        from homeassistant.util import dt as dt_util

        book = self.coordinator.receipts
        st = book.stats(dt_util.now().date(), self.coordinator.weekly_budget)
        last = book.listing()[:1]
        return {"receipts": st["month"]["count"], "saved": st["month"]["saved"], "by_store": st["by_store"],
                "by_aisle": st["by_aisle"], "months": st["months"], "last_receipt": last[0] if last else None}


class WeekSpendSensor(GrocerySpendSensor):
    """Spend this week (Mon-Sun) from scanned receipts, against the weekly budget."""

    _attr_name = "Grocery spend this week"

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_grocery_spend_week"

    @property
    def native_value(self) -> float:
        from homeassistant.util import dt as dt_util

        return self.coordinator.receipts.stats(dt_util.now().date())["week"]["spend"]

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        from homeassistant.util import dt as dt_util

        return self.coordinator.receipts.stats(dt_util.now().date(), self.coordinator.weekly_budget)["week"]


class ShopModeSensor(_ListSensor):
    """What to pick up in the store you're in, by aisle."""

    _attr_name = "Shop mode"
    _attr_icon = "mdi:cart-outline"
    _attr_native_unit_of_measurement = "items"
    _key = "shop_mode"

    @property
    def native_value(self) -> int:
        return len(self.coordinator.shop_rows)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self.coordinator
        priced = [r["price"] for r in c.shop_rows if r.get("price") is not None]
        return {
            "rows": c.shop_rows,
            "shop_at": c.shop_at or None,
            "elsewhere": c.shop_elsewhere,
            "estimate": round(sum(priced), 2),
            "ticked": c.list_done,
            "last_ticked": c.last_ticked["summary"] if c.last_ticked else None,
            **_list_attrs(c),
        }


def _list_attrs(c: GrocerySaverCoordinator) -> dict[str, Any]:
    x = c.book.get(c.active_list) or {}
    return {"list": c.list_name(c.active_list), "list_key": c.active_list,
            "list_owner": x.get("owner", ""), "lists": c.lists_view()}
