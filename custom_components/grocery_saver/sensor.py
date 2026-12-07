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

BIG_ATTRS = frozenset({"split_by_store", "rows", "specials", "fake_specials", "unpriced", "results", "deals", "fake", "pending", "candidates"})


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
        }
