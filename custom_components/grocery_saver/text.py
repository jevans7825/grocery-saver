"""Product search box for Grocery Saver."""

from __future__ import annotations

from homeassistant.components.text import TextEntity, TextMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN, device_info
from .coordinator import GrocerySaverCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([ProductSearch(entry.runtime_data, entry), QuickAdd(entry.runtime_data, entry),
                        WatchAdd(entry.runtime_data, entry), NewList(entry.runtime_data, entry)])


class ProductSearch(CoordinatorEntity[GrocerySaverCoordinator], TextEntity):
    """Type a product here to search every store."""

    _attr_has_entity_name = True
    _attr_name = "Product search"
    _attr_icon = "mdi:magnify"
    _attr_mode = TextMode.TEXT
    _attr_native_max = 100

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_product_search"
        self._attr_device_info = device_info(entry.entry_id)

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> str:
        return self.coordinator.search_query

    async def async_set_value(self, value: str) -> None:
        # Run in the background so the box doesn't wait on slow stores.
        self.hass.async_create_task(self.coordinator.async_search(value))
        self.coordinator.search_query = value.strip()
        self.async_write_ha_state()


class QuickAdd(CoordinatorEntity[GrocerySaverCoordinator], TextEntity):
    """Type "milk, 2 bread, eggs" to add several items at once."""

    _attr_has_entity_name = True
    _attr_name = "Add to list"
    _attr_icon = "mdi:playlist-plus"
    _attr_mode = TextMode.TEXT
    _attr_native_max = 255

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry.entry_id}_quick_add"
        self._attr_device_info = device_info(entry.entry_id)
        self._value = ""

    @property
    def available(self) -> bool:
        return True

    @property
    def native_value(self) -> str:
        return self._value

    async def async_set_value(self, value: str) -> None:
        from .shopping import split_items

        items = split_items(value)
        if items:
            await self.coordinator.async_add_items(items)
        # Clear the box so it's ready for the next thing.
        self._value = ""
        self.async_write_ha_state()


class WatchAdd(QuickAdd):
    """Type "milk 2L, eggs" to start watching their prices."""

    _attr_name = "Add to watch list"
    _attr_icon = "mdi:eye-plus-outline"

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_watch_add"

    async def async_set_value(self, value: str) -> None:
        from .shopping import split_items

        for item in split_items(value):
            self.coordinator.watch_add(item)
        self._value = ""
        self.async_write_ha_state()


class NewList(QuickAdd):
    """Type a name like "Movie night" to start a new shopping list."""

    _attr_name = "New shopping list"
    _attr_icon = "mdi:playlist-star"
    _attr_native_max = 40

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        super().__init__(coordinator, entry)
        self._attr_unique_id = f"{entry.entry_id}_new_list"

    async def async_set_value(self, value: str) -> None:
        from homeassistant.exceptions import HomeAssistantError

        self._value = ""
        self.async_write_ha_state()
        if value.strip():
            try:
                await self.coordinator.async_create_list(value)
            except ValueError as err:
                raise HomeAssistantError(str(err)) from err
