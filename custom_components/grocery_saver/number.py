"""Weekly grocery budget."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import device_info
from .coordinator import GrocerySaverCoordinator


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback) -> None:
    async_add_entities([WeeklyBudget(entry.runtime_data, entry)])


class WeeklyBudget(NumberEntity):
    """How much you want to spend on groceries each week (0 = no budget)."""

    _attr_has_entity_name = True
    _attr_name = "Weekly grocery budget"
    _attr_icon = "mdi:piggy-bank-outline"
    _attr_native_min_value = 0
    _attr_native_max_value = 2000
    _attr_native_step = 5
    _attr_native_unit_of_measurement = "AUD"
    _attr_mode = NumberMode.BOX

    def __init__(self, coordinator: GrocerySaverCoordinator, entry: ConfigEntry) -> None:
        self.coordinator = coordinator
        self._attr_unique_id = f"{entry.entry_id}_weekly_budget"
        self._attr_device_info = device_info(entry.entry_id)

    async def async_added_to_hass(self) -> None:
        book = self.coordinator.receipts
        if book is not None:
            self.async_on_remove(book.add_listener(self.async_write_ha_state))

    @property
    def native_value(self) -> float:
        return self.coordinator.weekly_budget

    async def async_set_native_value(self, value: float) -> None:
        self.coordinator.weekly_budget = float(value)
        self.coordinator.budget_alerted = []
        self.coordinator._save()
        self.async_write_ha_state()
        book = self.coordinator.receipts
        if book is not None:
            book._changed()
            await book._check_budget()
