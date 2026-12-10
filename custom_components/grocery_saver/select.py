"""Pick a shopping/watch list item to fix its product matches."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .compare import STORE_NAMES
from .const import device_info
from .coordinator import GrocerySaverCoordinator

NONE = "Choose an item…"


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([FixItem(entry.runtime_data, entry), ListOrder(entry.runtime_data, entry),
                        ShopAt(entry.runtime_data, entry), ShowingList(entry.runtime_data, entry),
                        WatchSort(entry.runtime_data, entry)])


class FixItem(CoordinatorEntity[GrocerySaverCoordinator], SelectEntity):
    _attr_has_entity_name = True
    _attr_name = "Fix a match"
    _attr_icon = "mdi:swap-horizontal"

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_fix_item"
        self._attr_device_info = device_info(entry.entry_id)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.add_watch_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return True

    @property
    def options(self) -> list[str]:
        return [NONE, *self.coordinator.fix_options()]

    @property
    def current_option(self) -> str:
        cur = self.coordinator.fix_item
        return cur if cur and cur in self.options else NONE

    async def async_select_option(self, option: str) -> None:
        self.hass.async_create_task(self.coordinator.async_fix_select(None if option == NONE else option))

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        c = self.coordinator
        return {
            "loading": c.fix_loading,
            "candidates": [{**x, "store": STORE_NAMES.get(x["store"], x["store"])} for x in c.fix_candidates],
        }


ORDERS = {"aisle": "By aisle", "store": "By cheapest store"}


class ListOrder(CoordinatorEntity[GrocerySaverCoordinator], SelectEntity):
    """Sort the shopping list by aisle, or by the store where each item is cheapest."""

    _attr_has_entity_name = True
    _attr_name = "Shopping list order"
    _attr_icon = "mdi:sort"
    _attr_options = list(ORDERS.values())

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_list_order"
        self._attr_device_info = device_info(entry.entry_id)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.add_list_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return True

    @property
    def current_option(self) -> str:
        return ORDERS.get(self.coordinator.list_order, ORDERS["aisle"])

    async def async_select_option(self, option: str) -> None:
        key = next((k for k, v in ORDERS.items() if v == option), "aisle")
        await self.coordinator.async_set_order(key)


ANY = "Any store"


class ShopAt(ListOrder):
    """Which store you're in, so shop mode only shows what's cheapest there."""

    _attr_name = "Shopping at"
    _attr_icon = "mdi:store-marker-outline"
    _attr_options = [ANY, "Aldi", "Woolworths", "Coles", "IGA"]

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_shop_at"

    @property
    def current_option(self) -> str:
        return self.coordinator.shop_at or ANY

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_shop_at("" if option == ANY else option)


class ShowingList(ListOrder):
    """Which shopping list the dashboards show (main list, someone's own, Movie night...)."""

    _attr_name = "Showing list"
    _attr_icon = "mdi:format-list-group"

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_showing_list"

    @property
    def options(self) -> list[str]:
        return [x["name"] for x in self.coordinator.lists_view()]

    @property
    def current_option(self) -> str:
        return self.coordinator.list_name(self.coordinator.active_list)

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_show_list(option)


WATCH_SORTS = {"deals": "Deals first", "name": "A to Z", "price": "Cheapest first", "store": "By store"}


class WatchSort(CoordinatorEntity[GrocerySaverCoordinator], SelectEntity):
    """How the watch list is sorted on the dashboard."""

    _attr_has_entity_name = True
    _attr_name = "Watch list sort"
    _attr_icon = "mdi:sort"
    _attr_options = list(WATCH_SORTS.values())

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_watch_sort"
        self._attr_device_info = device_info(entry.entry_id)

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self.async_on_remove(self.coordinator.add_watch_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return True

    @property
    def current_option(self) -> str:
        return WATCH_SORTS.get(self.coordinator.watch_sort, WATCH_SORTS["deals"])

    async def async_select_option(self, option: str) -> None:
        await self.coordinator.async_set_watch_sort(next((k for k, v in WATCH_SORTS.items() if v == option), "deals"))
